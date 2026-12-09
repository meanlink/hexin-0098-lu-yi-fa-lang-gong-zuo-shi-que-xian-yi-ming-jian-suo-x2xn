"""Phrase-lattice lookup with explicit quarantine and caption-level alignment."""
from collections import defaultdict

from domain import editions, lexemes, specimens
from domain.fields import LANGUAGES, enum, integer, lex_tokens, text


def scoped(row,context):
    return (
        lexemes.applies(row,context)
        and context["material"] in ("any",row["root_material"])
        and context["phase"] in ("any",row["phase"])
    )


def phrase_lattice(rows,context):
    by_start = defaultdict(dict)
    for row in rows:
        if scoped(row,context):
            term = tuple(row["lexeme"].split())
            by_start[term[0]].setdefault(term,[]).append(row)
    return {initial:sorted(entries.items(),key=lambda entry:(-len(entry[0]),entry[0]))
            for initial,entries in by_start.items()}


def scan(words,lattice):
    i=0
    while i<len(words):
        for term,claims in lattice.get(words[i],()):
            end = i+len(term)
            if words[i:end]==term:
                yield i,end,term,claims
                i=end
                break
        else:
            i+=1


def corrections(rows,eligible):
    index = {row["claim"]:row for row in rows}
    fixed = set()
    for row,_ in eligible:
        earlier = row["supersedes"]
        while earlier and earlier not in fixed:
            fixed.add(earlier)
            original = index.get(earlier)
            earlier = original["supersedes"] if original else None
    return fixed


def resolution(conn,claims,context,head):
    top_precision = max(lexemes.precision(row,context) for row in claims)
    finalists = [row for row in claims if lexemes.precision(row,context)==top_precision]
    vetted = [(row,editions.checked(conn,row,head)) for row in finalists]
    eligible = [(row,proof) for row,proof in vetted if proof]
    repaired = corrections(claims,eligible)
    blocked = [row for row,proof in vetted if not proof and row["claim"] not in repaired]
    if blocked:
        return ("translation_quarantined" if any(row["state"]=="withdrawn" for row in blocked)
                else "translation_evidence_changed"),None
    if len({(row["defect"],row["defect_revision"]) for row,_ in eligible})>1:
        return "context_required",None
    return None,min(eligible,key=lambda pair:(-pair[1]["score"],pair[0]["claim"]))


def public_proof(proof):
    return [
        {"source":citation["source"],"revision":citation["source_revision"],"authority":citation["authority"],
         "binding_ref":citation["binding_ref"],"title":citation["name"],"page":citation["page_label"],
         "excerpt":citation["excerpt"],"stance":citation["stance"]}
        for citation in proof["citations"]
    ]


def expressed(conn,source,targets,context,head):
    by_lexeme = defaultdict(list)
    for target in targets:
        if scoped(target,context):
            by_lexeme[target["lexeme"]].append(target)
    eligible = []
    for variants in by_lexeme.values():
        reason,result = resolution(conn,variants,context,head)
        if not reason:
            item,proof = result
            if (item["defect"],item["defect_revision"])==(source["defect"],source["defect_revision"]):
                eligible.append((item,proof))
    return min(
        eligible,key=lambda pair:(-lexemes.precision(pair[0],context),-pair[1]["score"],pair[0]["printed_term"]),
        default=None,
    )


def result_for(conn, alignment, translations, context, release, target_locale, limit):
    left,proof = alignment
    paired = expressed(conn,left,translations,context,release["generation"])
    if not paired:
        return {"state":"aligned_term_unavailable"}
    right,right_proof = paired
    examples = specimens.aligned_plates(conn,left["defect"],left["defect_revision"],target_locale,limit)
    return {
        "state":"matched" if examples else "caption_unavailable",
        "defect":left["defect"],"defect_revision":left["defect_revision"],
        "source":{"claim":left["claim"],"printed_term":left["printed_term"],
                  "decision_version":left["decision_version"],"proof":public_proof(proof)},
        "target":{"claim":right["claim"],"printed_term":right["printed_term"],
                  "decision_version":right["decision_version"],"proof":public_proof(right_proof)},
        "specimens":examples,
    }


def cross_lookup(conn,body,role=None):
    query = text(body,"query",maximum=200)
    source_locale = enum(body,"source_locale",LANGUAGES)
    target_locale = enum(body,"target_locale",LANGUAGES)
    context = lexemes.context(body)
    limit = integer({**body,"limit":body.get("limit",5)},"limit",1,20)
    release = editions.head(conn)
    if not release:
        return {"state":"edition_pending","matches":[]}
    stamp = {"generation":release["generation"],"release_digest":release["digest"],
             "source_locale":source_locale,"target_locale":target_locale,"context":context}
    if body.get("expected_generation") is not None:
        expected = integer(body,"expected_generation",0,1000000)
        if expected!=release["generation"]:
            return {**stamp,"state":"generation_changed","matches":[]}
    sources = editions.stamps(conn,source_locale,ever=True)
    targets = sources if source_locale==target_locale else editions.stamps(conn,target_locale,ever=True)
    result = []
    used = set()
    for start,end,term,options in scan(lex_tokens(query),phrase_lattice(sources,context)):
        reason,alignment = resolution(conn,options,context,release["generation"])
        key = (term,reason,alignment[0]["claim"] if alignment else None)
        if key in used:
            continue
        used.add(key)
        metadata = {"term":" ".join(term),"start_token":start,"end_token":end}
        if reason:
            result.append({**metadata,"state":reason})
        else:
            narrowed = {**context,"material":alignment[0]["root_material"],"phase":alignment[0]["phase"]}
            found = result_for(conn,alignment,targets,narrowed,release,target_locale,limit)
            result.append({**metadata,**found})
        if len(result)==limit:
            break
    return {**stamp,"state":"results" if result else "no_terms","matches":result}
