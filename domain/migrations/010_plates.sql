CREATE TABLE specimen_heads(
    plate TEXT PRIMARY KEY,
    image_ref TEXT UNIQUE NOT NULL,
    firing_batch TEXT NOT NULL,
    inspected_on TEXT NOT NULL,
    head_revision INTEGER NOT NULL CHECK(head_revision>0),
    hidden INTEGER NOT NULL DEFAULT 0 CHECK(hidden IN (0,1)),
    hide_reason TEXT,
    CHECK(hidden = (hide_reason IS NOT NULL))
) WITHOUT ROWID;

CREATE TABLE specimen_revisions(
    plate TEXT NOT NULL REFERENCES specimen_heads(plate),
    revision INTEGER NOT NULL CHECK(revision>0),
    defect TEXT NOT NULL,
    defect_revision INTEGER NOT NULL,
    depth_microns INTEGER NOT NULL CHECK(depth_microns BETWEEN 0 AND 5000),
    magnification INTEGER NOT NULL CHECK(magnification BETWEEN 1 AND 150),
    observation TEXT NOT NULL,
    PRIMARY KEY(plate,revision),
    FOREIGN KEY(defect,defect_revision) REFERENCES defect_revisions(defect,revision)
) WITHOUT ROWID;

CREATE INDEX specimen_defect ON specimen_revisions(defect,defect_revision,plate);

CREATE TABLE specimen_captions(
    plate TEXT NOT NULL,
    specimen_revision INTEGER NOT NULL,
    locale TEXT NOT NULL CHECK(locale IN ('en','fr','zh')),
    caption TEXT NOT NULL,
    curator TEXT NOT NULL,
    draft_revision INTEGER NOT NULL CHECK(draft_revision>0),
    approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0,1)),
    PRIMARY KEY(plate,specimen_revision,locale),
    FOREIGN KEY(plate,specimen_revision) REFERENCES specimen_revisions(plate,revision)
) WITHOUT ROWID;
