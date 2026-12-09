CREATE TABLE lexicon_releases(
    generation INTEGER PRIMARY KEY,
    release_name TEXT NOT NULL UNIQUE,
    previous_generation INTEGER REFERENCES lexicon_releases(generation),
    digest TEXT NOT NULL,
    signed_reference TEXT NOT NULL
);

CREATE TABLE lexicon_entries(
    generation INTEGER NOT NULL REFERENCES lexicon_releases(generation),
    claim TEXT NOT NULL REFERENCES translation_claims(claim),
    claim_decision INTEGER NOT NULL CHECK(claim_decision>0),
    proof_digest TEXT NOT NULL,
    source_score INTEGER NOT NULL CHECK(source_score>0),
    PRIMARY KEY(generation,claim)
) WITHOUT ROWID;

CREATE TABLE lexicon_review_flags(
    generation INTEGER NOT NULL,
    claim TEXT NOT NULL,
    reason TEXT NOT NULL CHECK(reason IN ('claim_withdrawn','decision_moved','evidence_changed','defect_revised')),
    seen_at INTEGER NOT NULL,
    PRIMARY KEY(generation,claim),
    FOREIGN KEY(generation,claim) REFERENCES lexicon_entries(generation,claim)
) WITHOUT ROWID;
