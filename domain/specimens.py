"""Reclassify photographs and sign captions for the exact inspected revision."""
from domain.fields import LANGUAGES, code, enum, fail, integer, observed_day, text
from domain.taxonomy import require_current


def plate(conn,key,revision=None):
    row = conn.execute(
        "SELECT h.*,r.revision,r.defect,r.defect_revision,r.depth_microns,r.magnification,r.observation "
        "FROM specimen_heads h JOIN specimen_revisions r USING(plate) "
        "WHERE h.plate=? AND r.revision=coalesce(?,h.head_revision)",(key,revision),
    ).fetchone()
    if row is None:
        fail("Unknown microscope photograph revision","plate_missing",404)
    return dict(row)


def record_plate(conn, body, role=None):
    key = code(body,"plate")
    previous = integer(body,"expected_revision",0,1000000)
    defect = code(body,"defect")
    version = integer(body,"defect_revision",1,1000000)
    sense = require_current(conn,defect,version)
    depth = integer(body,"depth_microns",0,5000)
    magnification = integer(body,"magnification",1,150)
    camera = code(body,"image_ref")
    batch = code(body,"firing_batch")
    taken = observed_day(body,"inspected_on")
    observation = text(body,"observation",minimum=12,maximum=240)
    if sense["family"]=="void" and not depth:
        fail("A reported void must have a measured nonzero depth","void_depth_missing",409)
    if previous:
        active = plate(conn,key)
        if active["head_revision"]!=previous or active["hidden"]:
            fail("Photograph is hidden or the inspection changed","inspection_changed",409)
        if (camera,batch,taken)!=(active["image_ref"],active["firing_batch"],active["inspected_on"]):
            fail("Photo accession and firing metadata are immutable","photo_identity",409)
        conn.execute("UPDATE specimen_heads SET head_revision=? WHERE plate=?",(previous+1,key))
    else:
        conn.execute("INSERT INTO specimen_heads VALUES(?,?,?,?,1,0,NULL)",(key,camera,batch,taken))
    conn.execute("INSERT INTO specimen_revisions VALUES(?,?,?,?,?,?,?)",
                 (key,previous+1,defect,version,depth,magnification,observation))
    return plate(conn,key)


def active_plate(conn,key,revision):
    thing = plate(conn,key)
    if thing["hidden"] or thing["head_revision"]!=revision:
        fail("Photograph is hidden or the inspection changed","inspection_changed",409)
    require_current(conn,thing["defect"],thing["defect_revision"])
    return thing


def hide_plate(conn, body, role=None):
    key = code(body,"plate")
    revision = integer(body,"expected_revision",1,1000000)
    plate(conn,key,revision)
    if plate(conn,key)["head_revision"]!=revision:
        fail("Latest inspection is different","inspection_changed",409)
    note = text(body,"reason",minimum=12)
    conn.execute("UPDATE specimen_heads SET hidden=1,hide_reason=? WHERE plate=?",(note,key))
    return {"plate":key,"revision":revision,"reason":note,"state":"hidden"}


def caption_values(conn,key,revision,locale):
    row = conn.execute(
        "SELECT * FROM specimen_captions WHERE plate=? AND specimen_revision=? AND locale=?",
        (key,revision,locale),
    ).fetchone()
    return dict(row) if row else None


def caption_inputs(conn,body):
    key,revision = code(body,"plate"),integer(body,"specimen_revision",1,1000000)
    active_plate(conn,key,revision)
    locale = enum(body,"locale",LANGUAGES)
    expected = integer(body,"expected_caption",0,1000000)
    caption = caption_values(conn,key,revision,locale)
    if expected != (caption["draft_revision"] if caption else 0):
        fail("Caption was revised before review","caption_changed",409)
    return key,revision,locale,expected,caption


def write_caption(conn,body,role=None):
    key,revision,locale,expected,_ = caption_inputs(conn,body)
    caption = text(body,"caption",minimum=12,maximum=300)
    curator = code(body,"curator")
    conn.execute(
        "INSERT INTO specimen_captions VALUES(?,?,?,?,?,?,0) ON CONFLICT(plate,specimen_revision,locale) "
        "DO UPDATE SET caption=excluded.caption,curator=excluded.curator,draft_revision=excluded.draft_revision,approved=0",
        (key,revision,locale,caption,curator,expected+1),
    )
    return caption_values(conn,key,revision,locale)


def approve_caption(conn,body,role=None):
    key,revision,locale,_,caption = caption_inputs(conn,body)
    if not caption or code(body,"curator")!=caption["curator"]:
        fail("Approval must name the caption curator","caption_curator",409)
    conn.execute(
        "UPDATE specimen_captions SET approved=1 WHERE plate=? AND specimen_revision=? AND locale=?",
        (key,revision,locale),
    )
    return caption_values(conn,key,revision,locale)


def aligned_plates(conn,defect,revision,locale,limit):
    rows = conn.execute(
        "SELECT h.plate,h.image_ref,h.firing_batch,h.inspected_on,r.revision,r.depth_microns,r.magnification,"
        "c.caption,c.curator,c.draft_revision AS caption_revision,c.locale "
        "FROM specimen_heads h JOIN specimen_revisions r USING(plate) JOIN specimen_captions c USING(plate) "
        "WHERE h.hidden=0 AND h.head_revision=r.revision AND c.specimen_revision=r.revision "
        "AND r.defect=? AND r.defect_revision=? AND c.locale=? AND c.approved=1 "
        "ORDER BY h.inspected_on DESC,h.plate LIMIT ?",
        (defect,revision,locale,limit),
    )
    return [dict(row) for row in rows]


def inspect_plate(conn,body,role=None):
    result = plate(conn,code(body,"plate"))
    result["captions"] = [dict(row) for row in conn.execute(
        "SELECT * FROM specimen_captions WHERE plate=? AND specimen_revision=? ORDER BY locale",
        (result["plate"],result["revision"]),
    )]
    return result
