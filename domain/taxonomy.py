"""Version the observable distinctions in the enamel bench's defect atlas."""
from domain.fields import MATERIALS, PHASES, code, enum, fail, integer, text

PROPERTIES = ("family","phase","root_material")
FIELDS = ("visible_signature","differentiator","safety_note","sample_treatment")


def current(conn, key, revision=None):
    row = conn.execute(
        "SELECT r.*,h.head_revision,h.retired,h.retirement_reason FROM defect_heads h JOIN defect_revisions r USING(defect) "
        "WHERE h.defect=? AND r.revision=COALESCE(?,h.head_revision)",(key,revision),
    ).fetchone()
    if row is None:
        fail(f"Unknown defect revision for {key}","defect_missing",404)
    return dict(row)


def require_current(conn, key, revision):
    value = current(conn,key)
    if value["retired"]:
        fail("Defect family entry was retired","defect_retired",409)
    if revision != value["revision"]:
        fail(f"Defect {key} changed to revision {value['revision']}","defect_moved",409)
    return value


def record(conn, body, role=None):
    key = code(body,"defect")
    previous = integer(body,"expected_revision",0,1000000)
    family = enum(body,"family",("void","separation","colour"))
    phase = enum(body,"phase",PHASES)
    material = enum(body,"root_material",MATERIALS)
    notes = {name:text(body,name,minimum=8,maximum=240) for name in FIELDS}
    severity = integer(body,"severity",1,3)
    if notes["visible_signature"].casefold() == notes["differentiator"].casefold():
        fail("Differentiate the feature from a look-alike observation","indistinct_feature",409)
    if previous:
        active = require_current(conn,key,previous)
        if (family,phase,material) != tuple(active[name] for name in PROPERTIES):
            fail("A change of substrate, stage or morphology needs a new sense code","sense_split",409)
        conn.execute("UPDATE defect_heads SET head_revision=? WHERE defect=?",(previous+1,key))
    else:
        conn.execute("INSERT INTO defect_heads VALUES(?,1,0,NULL)",(key,))
    conn.execute(
        "INSERT INTO defect_revisions VALUES(?,?,?,?,?,?,?,?,?,?)",
        (key,previous+1,family,phase,material,*notes.values(),severity),
    )
    return current(conn,key)


def retire(conn, body, role=None):
    key = code(body,"defect")
    revision = integer(body,"expected_revision",1,1000000)
    require_current(conn,key,revision)
    reason = text(body,"reason",minimum=12)
    conn.execute("UPDATE defect_heads SET retired=1,retirement_reason=? WHERE defect=?",(reason,key))
    return {"defect":key,"revision":revision,"state":"retired","reason":reason}


def lookup(conn, body, role=None):
    key = code(body,"defect")
    version = integer(body,"revision",1,1000000) if body.get("revision") is not None else None
    if role=="viewer":
        active = current(conn,key)
        return require_current(conn,key,version if version else active["revision"])
    return current(conn,key,version)


def browse(conn, body, role=None):
    filters = {"family":("void","separation","colour"),"root_material":MATERIALS,"phase":PHASES}
    clauses = ["h.retired=0","r.revision=h.head_revision"]
    args = []
    for key,options in filters.items():
        if key in body:
            clauses.append(f"r.{key}=?")
            args.append(enum(body,key,options))
    if "minimum_severity" in body:
        clauses.append("r.severity>=?")
        args.append(integer(body,"minimum_severity",1,3))
    where = " AND ".join(clauses)
    rows = conn.execute(
        "SELECT r.defect,r.revision,r.family,r.phase,r.root_material,r.visible_signature,r.severity "
        f"FROM defect_revisions r JOIN defect_heads h USING(defect) WHERE {where} ORDER BY r.defect",args,
    )
    return {"defects":[dict(row) for row in rows]}


def check_scope(conn,key,revision,material,phase):
    item = require_current(conn,key,revision)
    if material not in ("any",item["root_material"]):
        fail("The term scope excludes the defect's substrate","wrong_term_material",409)
    if phase not in ("any",item["phase"]):
        fail("The term scope excludes the defect's process stage","wrong_term_phase",409)
    return item


def nearby_observations(conn, item):
    rows = list(conn.execute(
        "SELECT r.* FROM defect_revisions r JOIN defect_heads h USING(defect) "
        "WHERE r.revision=h.head_revision AND r.defect<>? AND h.retired=0",
        (item["defect"],),
    ))
    weighted = []
    for row in rows:
        signals = {
            "family":2 if row["family"]==item["family"] else 0,
            "stage":2 if row["phase"]==item["phase"] else 0,
            "substrate":1 if row["root_material"]==item["root_material"] else 0,
        }
        similarity = sum(signals.values())
        if similarity>=2:
            weighted.append({"defect":row["defect"],"revision":row["revision"],
                             "distinction":row["differentiator"],"signals":signals,"priority":similarity})
    return sorted(weighted,key=lambda alternative:(-alternative["priority"],alternative["defect"]))[:6]


def compare_observations(conn, body, role=None):
    item = lookup(conn,body)
    return {"reference":item,"lookalikes":nearby_observations(conn,item)}
