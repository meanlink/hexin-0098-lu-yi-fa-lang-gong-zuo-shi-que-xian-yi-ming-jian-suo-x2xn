"""Append-only record of every refusal to serve a stale translation or caption.

Search never deletes historical claims or captions. When a previously signed
rendering can no longer be shown (withdrawal, lost evidence, source retraction,
re-signed caption, hidden plate), the refusal is attested in an immutable ledger
row. The ledger is write-once and never purged, so a curator review cannot lose
the reason an old rendering was taken out of the answer set.
"""
from hashlib import sha256
import json

from domain.fields import LANGUAGES, code, enum, fail, integer, text

SUBJECTS = ("translation_claim", "specimen_caption")
REASONS = (
    "claim_withdrawn", "decision_moved", "evidence_changed", "defect_revised",
    "source_retracted", "caption_resigned", "plate_hidden", "aligned_term_unavailable",
)


def digest(generation, kind, ref, locale, reason, detail):
    payload = {"generation": generation, "kind": kind, "ref": ref, "locale": locale,
               "reason": reason, "detail": detail}
    return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def record(conn, generation, kind, ref, locale, reason, detail):
    if kind not in SUBJECTS:
        fail("Unknown reconciliation subject", "ledger_subject")
    if reason not in REASONS:
        fail("Unknown reconciliation reason", "ledger_reason")
    if locale not in LANGUAGES:
        fail("Ledger locale must be a catalogue language", "ledger_locale")
    detail = text({"detail": detail}, "detail", minimum=4, maximum=280)
    seal = digest(generation, kind, ref, locale, reason, detail)
    # Idempotent under retries: the same refusal keeps one immutable row.
    conn.execute(
        "INSERT OR IGNORE INTO reconciliation_ledger"
        "(generation,subject_kind,subject_ref,locale,reason,detail,digest) "
        "VALUES(?,?,?,?,?,?,?)",
        (generation, kind, ref, locale, reason, detail, seal),
    )
    return seal


def review_ledger(conn, body, role=None):
    filters, clauses, args = [], [], []
    if "generation" in body:
        clauses.append("generation=?")
        args.append(integer(body, "generation", 0, 1000000))
    if "subject_ref" in body:
        clauses.append("subject_ref=?")
        args.append(code(body, "subject_ref"))
    if "reason" in body:
        reason = enum(body, "reason", REASONS)
        clauses.append("reason=?")
        args.append(reason)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = conn.execute(
        "SELECT ledger_id,occurred_at,generation,subject_kind,subject_ref,locale,reason,detail,digest "
        f"FROM reconciliation_ledger{where} ORDER BY ledger_id DESC LIMIT 200", args,
    )
    entries = [dict(row) for row in rows]
    return {"count": len(entries), "entries": entries}
