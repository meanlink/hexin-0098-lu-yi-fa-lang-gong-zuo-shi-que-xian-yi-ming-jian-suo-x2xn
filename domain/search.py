"""Phrase-lattice lookup with sentence-level context, quarantine and caption alignment.

A query may be a single dictionary word ("pit") or a complete microscopy sentence
that already names the substrate ("铜胎 42 微米的 pit，孔缘无隆起"). Consecutive Han
characters are kept in one token run so a signed term can be found inside a longer
sentence. Substrate and process words inside the sentence resolve ambiguity; only a
bare object word without context is returned as needing completion.
"""
from collections import defaultdict

from domain import context as context_mod
from domain import editions, evidence, lexemes, reconciliation
from domain.fields import LANGUAGES, enum, fail, integer, lex_tokens, text

BATCH_LIMIT = 120


def phrase_lattice(rows, search_context):
    by_start = defaultdict(dict)
    for row in rows:
        if lexemes.applies(row, search_context):
            term = tuple(row["lexeme"].split())
            by_start[term[0]].setdefault(term, []).append(row)
    return {
        initial: sorted(entries.items(), key=lambda entry: (-len(entry[0]), entry[0]))
        for initial, entries in by_start.items()
    }


def han_index(rows):
    """Single Han-run terms kept separately for substring matching inside sentences."""
    terms = set()
    for row in rows:
        parts = tuple(row["lexeme"].split())
        if len(parts) == 1 and any("㐀" <= ch <= "鿿" for ch in parts[0]):
            terms.add(parts[0])
    return sorted(terms, key=lambda part: (-len(part), part))


def candidates_at(words, i, lattice, han_terms):
    token = words[i]
    exact = lattice.get(token, ())
    if exact:
        return [(i, i + len(term), term, claims) for term, claims in exact]
    # A longer Han sentence run (e.g. 蓝釉中的针孔) still contains a signed term (针孔).
    nested = [term for term in han_terms if term in token]
    return [(i, i + 1, (term,), options) for term in nested
            for options in dict(lattice.get(term, ())).values()]


def scan(words, lattice, han_terms):
    i = 0
    while i < len(words):
        choices = candidates_at(words, i, lattice, han_terms)
        if choices:
            # Longest, most specific phrase wins at each position.
            start, end, term, claims = max(
                choices, key=lambda item: (len(item[2]), -item[0]))
            yield start, end, term, claims
            i = end
        else:
            i += 1


def corrections(rows, eligible):
    index = {row["claim"]: row for row in rows}
    fixed = set()
    for row, _ in eligible:
        earlier = row["supersedes"]
        while earlier and earlier not in fixed:
            fixed.add(earlier)
            original = index.get(earlier)
            earlier = original["supersedes"] if original else None
    return fixed


class SearchPlan:
    """Read-mostly snapshot reused by every query in a batch request."""

    def __init__(self, conn):
        self.conn = conn
        self.release = editions.head(conn)
        self.generation = self.release["generation"] if self.release else 0
        self._stamps = {}
        self._lattices = {}
        self._han = {}
        self._proofs = {}
        self._plates = None

    def ledger(self, kind, ref, locale, reason, detail):
        """Attest a refusal inside the same transaction that produced the answer."""
        reconciliation.record(self.conn, self.generation, kind, ref, locale, reason, detail)

    def stamps(self, locale):
        if locale not in self._stamps:
            self._stamps[locale] = editions.stamps(self.conn, locale, ever=True)
        return self._stamps[locale]

    def lattice(self, locale, search_context):
        key = (locale, search_context["material"], search_context["phase"])
        if key not in self._lattices:
            rows = self.stamps(locale)
            self._lattices[key] = phrase_lattice(rows, search_context)
            self._han[key] = han_index(rows)
        return self._lattices[key], self._han[key]

    def proof(self, row):
        """Current-proof check for a current-generation claim, evaluated once per claim."""
        if row["generation"] != self.generation:
            return None
        if row["claim_decision"] != row["decision_version"] or \
                row["proof_digest"] != row["decision_digest"]:
            return None
        cached = self._proofs.get(row["claim"])
        if cached is None:
            result = evidence.assess(self.conn, row["claim"])
            cached = result if result["eligible"] and \
                result["proof_digest"] == row["decision_digest"] else False
            self._proofs[row["claim"]] = cached
        return cached or None

    def plates(self, defect, revision, locale, limit):
        if self._plates is None:
            self._load_specimens()
        return self._plates.get((defect, revision, locale), [])[:limit]

    def _load_specimens(self):
        self._plates = defaultdict(list)
        # Served set: visible plates on their head revision with a signed caption.
        rows = self.conn.execute(
            "SELECT h.plate,h.image_ref,h.firing_batch,h.inspected_on,r.revision AS specimen_revision,"
            "r.defect,r.defect_revision,r.depth_microns,r.magnification,c.caption,c.curator,"
            "c.draft_revision AS caption_revision,c.locale "
            "FROM specimen_heads h JOIN specimen_revisions r USING(plate) "
            "JOIN specimen_captions c USING(plate) "
            "WHERE h.hidden=0 AND h.head_revision=r.revision AND c.specimen_revision=r.revision "
            "AND c.approved=1 ORDER BY h.inspected_on DESC,h.plate",
        )
        for raw in rows:
            row = dict(raw)
            self._plates[(row["defect"], row["defect_revision"], row["locale"])].append(row)
        self._attest_caption_refusals()

    def _attest_caption_refusals(self):
        # Hidden plates: every signed caption they still carry is refused.
        for raw in self.conn.execute(
            "SELECT h.plate,c.locale,c.draft_revision FROM specimen_heads h "
            "JOIN specimen_revisions r ON r.plate=h.plate AND r.revision=h.head_revision "
            "JOIN specimen_captions c ON c.plate=h.plate AND c.specimen_revision=r.revision "
            "WHERE h.hidden=1 AND c.approved=1",
        ):
            row = dict(raw)
            self.ledger("specimen_caption", row["plate"], row["locale"], "plate_hidden",
                        f"Plate {row['plate']} hidden; signed caption revision {row['draft_revision']} refused")
        # Captions waiting for a new signature after an edit on the live revision.
        for raw in self.conn.execute(
            "SELECT h.plate,c.locale,c.draft_revision FROM specimen_heads h "
            "JOIN specimen_revisions r ON r.plate=h.plate AND r.revision=h.head_revision "
            "JOIN specimen_captions c ON c.plate=h.plate AND c.specimen_revision=r.revision "
            "WHERE h.hidden=0 AND c.approved=0",
        ):
            row = dict(raw)
            self.ledger("specimen_caption", row["plate"], row["locale"], "caption_resigned",
                        f"Caption draft revision {row['draft_revision']} on {row['plate']} awaits re-approval")

    def checked(self, row):
        return self.proof(row)


def block_reason(plan, row):
    """Classify a current-generation claim that can no longer be served."""
    if row["state"] == "withdrawn":
        return "claim_withdrawn"
    if row["claim_decision"] != row["decision_version"] or \
            row["proof_digest"] != row["decision_digest"]:
        return "decision_moved"
    classification = plan.conn.execute(
        "SELECT head_revision,retired FROM defect_heads WHERE defect=?", (row["defect"],),
    ).fetchone()
    if classification and (classification["retired"]
                           or classification["head_revision"] != row["defect_revision"]):
        return "defect_revised"
    return "evidence_changed"


def resolution(plan, claims, search_context):
    top_precision = max(lexemes.precision(row, search_context) for row in claims)
    finalists = [row for row in claims
                 if lexemes.precision(row, search_context) == top_precision]
    vetted = [(row, plan.checked(row)) for row in finalists]
    eligible = [(row, proof) for row, proof in vetted if proof]
    repaired = corrections(claims, eligible)
    blocked = [row for row, proof in vetted if not proof and row["claim"] not in repaired]
    if blocked:
        for row in blocked:
            plan.ledger("translation_claim", row["claim"], row["locale"],
                        block_reason(plan, row),
                        f"Refused to serve {row['printed_term']!r} under generation {plan.generation}")
        return ("translation_quarantined" if any(row["state"] == "withdrawn" for row in blocked)
                else "translation_evidence_changed"), None
    if len({(row["defect"], row["defect_revision"]) for row, _ in eligible}) > 1:
        return "context_required", None
    return None, min(eligible, key=lambda pair: (-pair[1]["score"], pair[0]["claim"]))


def public_proof(proof):
    return [
        {"source": citation["source"], "revision": citation["source_revision"],
         "authority": citation["authority"], "binding_ref": citation["binding_ref"],
         "title": citation["name"], "page": citation["page_label"],
         "excerpt": citation["excerpt"], "stance": citation["stance"]}
        for citation in proof["citations"]
    ]


def expressed(plan, source, targets, search_context):
    by_lexeme = defaultdict(list)
    for target in targets:
        if lexemes.applies(target, search_context):
            by_lexeme[target["lexeme"]].append(target)
    eligible = []
    for variants in by_lexeme.values():
        reason, result = resolution(plan, variants, search_context)
        if not reason:
            item, proof = result
            if (item["defect"], item["defect_revision"]) == \
                    (source["defect"], source["defect_revision"]):
                eligible.append((item, proof))
    return min(
        eligible,
        key=lambda pair: (-lexemes.precision(pair[0], search_context),
                          -pair[1]["score"], pair[0]["printed_term"]),
        default=None,
    )


def result_for(plan, alignment, translations, search_context, target_locale, limit):
    left, proof = alignment
    paired = expressed(plan, left, translations, search_context)
    if not paired:
        plan.ledger("translation_claim", left["claim"], target_locale,
                    "aligned_term_unavailable",
                    f"No adjudicated {target_locale} equivalent for {left['printed_term']!r}")
        return {"state": "aligned_term_unavailable"}
    right, right_proof = paired
    examples = [
        {**row, "lexicon_generation": plan.generation,
         "caption_signed_revision": row["caption_revision"]}
        for row in plan.plates(left["defect"], left["defect_revision"], target_locale, limit)
    ]
    return {
        "state": "matched" if examples else "caption_unavailable",
        "defect": left["defect"], "defect_revision": left["defect_revision"],
        "source": {"claim": left["claim"], "printed_term": left["printed_term"],
                   "decision_version": left["decision_version"], "proof": public_proof(proof)},
        "target": {"claim": right["claim"], "printed_term": right["printed_term"],
                   "decision_version": right["decision_version"], "proof": public_proof(right_proof)},
        "specimens": examples,
    }


def stamp_for(release, source_locale, target_locale, search_context):
    if not release:
        return {"generation": 0}
    return {"generation": release["generation"], "release_digest": release["digest"],
            "source_locale": source_locale, "target_locale": target_locale,
            "context": {"material": search_context["material"], "phase": search_context["phase"]}}


def run_one(plan, body, source_locale, target_locale, limit):
    query = text(body, "query", maximum=200)
    explicit = lexemes.context(body)
    search_context = context_mod.infer_context(query, explicit)
    if not plan.release:
        return {**stamp_for(None, source_locale, target_locale, search_context),
                "state": "edition_pending", "matches": []}
    stamp = stamp_for(plan.release, source_locale, target_locale, search_context)
    if body.get("expected_generation") is not None:
        expected = integer(body, "expected_generation", 0, 1000000)
        if expected != plan.generation:
            return {**stamp, "state": "generation_changed", "matches": []}
    sources = plan.stamps(source_locale)
    targets = sources if source_locale == target_locale else plan.stamps(target_locale)
    lattice, han = plan.lattice(source_locale, search_context)
    result, used = [], set()
    for start, end, term, options in scan(lex_tokens(query), lattice, han):
        reason, alignment = resolution(plan, options, search_context)
        key = (term, reason, alignment[0]["claim"] if alignment else None)
        if key in used:
            continue
        used.add(key)
        metadata = {"term": " ".join(term), "start_token": start, "end_token": end,
                    "context_inferred": search_context["inferred"]}
        if reason:
            result.append({**metadata, "state": reason})
        else:
            narrowed = {**search_context,
                        "material": alignment[0]["root_material"],
                        "phase": alignment[0]["phase"]}
            found = result_for(plan, alignment, targets, narrowed, target_locale, limit)
            result.append({**metadata, **found})
        if len(result) == limit:
            break
    return {**stamp, "state": "results" if result else "no_terms", "matches": result}


def cross_lookup(conn, body, role=None):
    source_locale = enum(body, "source_locale", LANGUAGES)
    target_locale = enum(body, "target_locale", LANGUAGES)
    limit = integer({**body, "limit": body.get("limit", 5)}, "limit", 1, 20)
    plan = SearchPlan(conn)
    return run_one(plan, body, source_locale, target_locale, limit)


def batch_lookup(conn, body, role=None):
    """Serve up to 120 sentence searches against one shared, read-only snapshot."""
    source_locale = enum(body, "source_locale", LANGUAGES)
    target_locale = enum(body, "target_locale", LANGUAGES)
    queries = body.get("queries")
    if not isinstance(queries, list) or not queries:
        fail("queries must be a non-empty array of search items", "batch_queries_invalid")
    if len(queries) > BATCH_LIMIT:
        fail(f"A batch accepts at most {BATCH_LIMIT} descriptions", "batch_too_large", 413)
    if not all(isinstance(item, dict) and isinstance(item.get("query"), str) for item in queries):
        fail("Every batch item must be an object containing a query string", "batch_item_invalid")
    limit = integer({**body, "limit": body.get("limit", 5)}, "limit", 1, 20)
    plan = SearchPlan(conn)
    results = [run_one(plan, item, source_locale, target_locale, limit) for item in queries]
    head = stamp_for(plan.release, source_locale, target_locale,
                     {"material": "any", "phase": "any"})
    return {**head, "state": "batch_results", "submitted": len(queries),
            "returned": len(results), "results": results}
