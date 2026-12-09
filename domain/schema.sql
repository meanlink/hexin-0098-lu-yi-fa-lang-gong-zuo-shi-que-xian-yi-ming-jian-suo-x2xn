CREATE TABLE defect_heads(
    defect TEXT PRIMARY KEY,
    head_revision INTEGER NOT NULL CHECK(head_revision>0),
    retired INTEGER NOT NULL DEFAULT 0 CHECK(retired IN (0,1)),
    retirement_reason TEXT,
    CHECK(retired = (retirement_reason IS NOT NULL))
) WITHOUT ROWID;

CREATE TABLE defect_revisions(
    defect TEXT NOT NULL REFERENCES defect_heads(defect),
    revision INTEGER NOT NULL CHECK(revision>0),
    family TEXT NOT NULL CHECK(family IN ('void','separation','colour')),
    phase TEXT NOT NULL CHECK(phase IN ('application','firing','cooling')),
    root_material TEXT NOT NULL CHECK(root_material IN ('copper','steel','silver')),
    visible_signature TEXT NOT NULL,
    differentiator TEXT NOT NULL,
    safety_note TEXT NOT NULL,
    sample_treatment TEXT NOT NULL,
    severity INTEGER NOT NULL CHECK(severity BETWEEN 1 AND 3),
    PRIMARY KEY(defect,revision)
) WITHOUT ROWID;

CREATE INDEX defect_scope ON defect_revisions(root_material,phase,family);
