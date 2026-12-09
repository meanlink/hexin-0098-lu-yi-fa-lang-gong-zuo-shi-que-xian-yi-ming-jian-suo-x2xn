"""Store distinct translation hypotheses and terminal withdrawals by language and scope."""
from domain.fields import LANGUAGES, MATERIALS, PHASES, code, enum, fail, integer, lex_tokens, text
from domain.taxonomy import check_scope


def normalize(value, locale):
    parts = lex_tokens(value)
    if not 1 <= len(parts) <= 14:
        fail("Use a term of one to fourteen lexical units","term_token_count")
    contains_han = any(any("\u3400" <= char <= "\u9fff" for char in part) for part in parts)
    if contains_han != (locale=="zh"):
        fail("The term's script does not match its catalogue language","locale_script")
    return " ".join(parts)


def claim(conn,key):
    value = conn.execute("SELECT * FROM translation_claims WHERE claim=?",(key,)).fetchone()
    if not value:
        fail(f"Unknown translation claim {key}","claim_missing",404)
    return dict(value)


def context(body):
    return {field:enum(body,field,values+("any",)) if body.get(field) is not None else "any"
            for field,values in (("material",MATERIALS),("phase",PHASES))}


def scope(claim_row):
    return claim_row["material_scope"],claim_row["phase_scope"]


def applies(claim_row, search_context):
    return all(wanted=="any" or value in ("any",wanted)
               for wanted,value in zip((search_context["material"],search_context["phase"]),scope(claim_row)))


def precision(claim_row, search_context):
    return sum(wanted!="any" and wanted==value
               for wanted,value in zip((search_context["material"],search_context["phase"]),scope(claim_row)))


def validate_supersession(conn,older,locale,normalized,material,phase,defect,revision):
    record = claim(conn,older)
    if record["state"] != "withdrawn":
        fail("Replace a translation only after recording its withdrawal","correction_requires_withdrawal",409)
    if (locale,normalized,material,phase)!=(record["locale"],record["lexeme"],*scope(record)):
        fail("A correction must use the same spelling, locale and contextual scope","correction_scope",409)
    if (defect,revision)==(record["defect"],record["defect_revision"]):
        fail("A correction must identify a different sense or revision","correction_no_change",409)
    competing = conn.execute(
        "SELECT claim FROM translation_claims WHERE supersedes=? AND state<>'withdrawn'",(older,),
    ).fetchone()
    if competing:
        fail("This withdrawal already has a correction under review","already_corrected",409)


def propose(conn,body,role=None):
    key,defect = code(body,"claim"),code(body,"defect")
    locale = enum(body,"locale",LANGUAGES)
    printed = text(body,"term",maximum=96)
    normalized = normalize(printed,locale)
    revision = integer(body,"defect_revision",1,1000000)
    limits = context(body)
    material,phase = limits["material"],limits["phase"]
    check_scope(conn,defect,revision,material,phase)
    correction = code(body,"supersedes") if body.get("supersedes") is not None else None
    if correction:
        validate_supersession(conn,correction,locale,normalized,material,phase,defect,revision)
    note = text(body,"claim_note",minimum=12)
    conn.execute(
        "INSERT INTO translation_claims(claim,locale,lexeme,printed_term,defect,defect_revision,material_scope,"
        "phase_scope,claim_note,state,supersedes) VALUES(?,?,?,?,?,?,?,?,?,'proposed',?)",
        (key,locale,normalized,printed,defect,revision,material,phase,note,correction),
    )
    return claim(conn,key)


def withdraw(conn,body,role=None):
    key = code(body,"claim")
    row = claim(conn,key)
    expected = integer(body,"expected_decision",0,1000000)
    if row["decision_version"]!=expected or row["state"]=="withdrawn":
        fail("Translation decision is closed or has changed","decision_moved",409)
    reference = text(body,"reason",minimum=12)
    conn.execute(
        "UPDATE translation_claims SET state='withdrawn',decision_digest=NULL,withdrawal_reason=? "
        "WHERE claim=?", (reference,key),
    )
    return claim(conn,key)


def rivals(conn,body,role=None):
    locale = enum(body,"locale",LANGUAGES)
    term = normalize(text(body,"term",maximum=96),locale)
    limits = context(body)
    rows = [dict(row) for row in conn.execute(
        "SELECT * FROM translation_claims WHERE locale=? AND lexeme=? ORDER BY claim",(locale,term),
    )]
    options = [{"record":row,"precision":precision(row,limits)} for row in rows if applies(row,limits)]
    options.sort(key=lambda item:(item["record"]["state"]=="withdrawn",-item["precision"],item["record"]["claim"]))
    reviewing = {item["record"]["defect"] for item in options if item["record"]["state"]=="proposed"}
    return {"locale":locale,"lexeme":term,"context":limits,"claims":options,
            "different_senses":len({item["record"]["defect"] for item in options}),
            "unreviewed_senses":sorted(reviewing)}


def review_lineage(conn,body,role=None):
    starting = code(body,"claim")
    visited = set()
    previous = []
    row = claim(conn,starting)
    while row["supersedes"]:
        key = row["supersedes"]
        if key in visited:
            fail("Correction chain contains a cycle","claim_lineage_cycle",409)
        visited.add(key)
        row = claim(conn,key)
        previous.append({"claim":key,"defect":row["defect"],"revision":row["defect_revision"],
                         "reason":row["withdrawal_reason"],"decision":row["decision_version"]})
    current = claim(conn,starting)
    return {"claim":starting,"state":current["state"],"superseded":previous}
