CREATE TABLE evidence_sources(
    source TEXT PRIMARY KEY,
    authority TEXT NOT NULL,
    source_kind TEXT NOT NULL CHECK(source_kind IN ('handbook','catalogue','workshop')),
    head_revision INTEGER NOT NULL CHECK(head_revision>0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    withdrawal_note TEXT,
    CHECK(withdrawn=(withdrawal_note IS NOT NULL))
) WITHOUT ROWID;

CREATE TABLE evidence_revisions(
    source TEXT NOT NULL REFERENCES evidence_sources(source),
    revision INTEGER NOT NULL CHECK(revision>0),
    name TEXT NOT NULL,
    binding_ref TEXT NOT NULL,
    locale TEXT NOT NULL CHECK(locale IN ('en','fr','zh')),
    published_year INTEGER NOT NULL CHECK(published_year BETWEEN 1900 AND 2099),
    PRIMARY KEY(source,revision)
) WITHOUT ROWID;

CREATE TABLE alignment_attestations(
    claim TEXT NOT NULL REFERENCES translation_claims(claim),
    source TEXT NOT NULL,
    source_revision INTEGER NOT NULL,
    stance TEXT NOT NULL CHECK(stance IN ('supports','objects')),
    page_label TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    reviewer_note TEXT NOT NULL,
    PRIMARY KEY(claim,source,source_revision),
    FOREIGN KEY(source,source_revision) REFERENCES evidence_revisions(source,revision)
) WITHOUT ROWID;

CREATE INDEX attestations_sources ON alignment_attestations(source,source_revision,claim);
