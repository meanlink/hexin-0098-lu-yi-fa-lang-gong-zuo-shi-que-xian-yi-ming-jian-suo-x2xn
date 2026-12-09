CREATE TABLE translation_claims(
    claim TEXT PRIMARY KEY,
    locale TEXT NOT NULL CHECK(locale IN ('en','fr','zh')),
    lexeme TEXT NOT NULL,
    printed_term TEXT NOT NULL,
    defect TEXT NOT NULL,
    defect_revision INTEGER NOT NULL,
    material_scope TEXT NOT NULL CHECK(material_scope IN ('any','copper','silver','steel')),
    phase_scope TEXT NOT NULL CHECK(phase_scope IN ('any','application','firing','cooling')),
    claim_note TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('proposed','approved','withdrawn')),
    decision_version INTEGER NOT NULL DEFAULT 0 CHECK(decision_version>=0),
    decision_digest TEXT,
    decision_reference TEXT,
    withdrawal_reason TEXT,
    supersedes TEXT REFERENCES translation_claims(claim),
    FOREIGN KEY(defect,defect_revision) REFERENCES defect_revisions(defect,revision),
    UNIQUE(locale,lexeme,defect,defect_revision,material_scope,phase_scope),
    CHECK((state='approved') = (decision_digest IS NOT NULL)),
    CHECK((state='withdrawn') = (withdrawal_reason IS NOT NULL))
) WITHOUT ROWID;

CREATE INDEX translation_claim_terms ON translation_claims(locale,lexeme,state);
CREATE INDEX translation_claim_defects ON translation_claims(defect,defect_revision,locale,state);
