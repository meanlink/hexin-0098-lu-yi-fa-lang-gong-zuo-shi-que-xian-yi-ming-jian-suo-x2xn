-- Append-only reconciliation ledger.
-- Rows are never updated or deleted: every time a query refuses a stale
-- translation or signed caption, the refusal is attested here so a curator can
-- reconstruct why an old rendering was no longer served.
CREATE TABLE reconciliation_ledger(
    ledger_id INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    generation INTEGER NOT NULL,
    subject_kind TEXT NOT NULL CHECK(subject_kind IN ('translation_claim','specimen_caption')),
    subject_ref TEXT NOT NULL,
    locale TEXT NOT NULL CHECK(locale IN ('en','fr','zh')),
    reason TEXT NOT NULL CHECK(reason IN (
        'claim_withdrawn','decision_moved','evidence_changed','defect_revised',
        'source_retracted','caption_resigned','plate_hidden','aligned_term_unavailable'
    )),
    detail TEXT NOT NULL,
    digest TEXT NOT NULL UNIQUE
);

CREATE INDEX reconciliation_generation ON reconciliation_ledger(generation,subject_kind,subject_ref);
