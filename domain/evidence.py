"""Source-controlled claim adjudication with independently attributed support."""
from collections import defaultdict
from hashlib import sha256
import json

from domain.fields import LANGUAGES, code, enum, fail, integer, text
from domain.lexemes import claim
from domain.taxonomy import require_current
from runtime.errors import BusinessError

KINDS = ("handbook","catalogue","workshop")
WEIGHTS = {"handbook":4,"catalogue":2,"workshop":1}


def digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def source(conn,key,revision=None):
    row = conn.execute(
        "SELECT s.*,r.revision,r.name,r.binding_ref,r.locale,r.published_year "
        "FROM evidence_sources s JOIN evidence_revisions r USING(source) "
        "WHERE s.source=? AND r.revision=COALESCE(?,s.head_revision)",(key,revision),
    ).fetchone()
    if row is None:
        fail("Unknown edition of evidence source","evidence_missing",404)
    return dict(row)


def register_source(conn,body,role=None):
    key = code(body,"source")
    authority = code(body,"authority")
    prior = integer(body,"expected_revision",0,1000000)
    kind = enum(body,"source_kind",KINDS)
    locale = enum(body,"locale",LANGUAGES)
    name = text(body,"name",minimum=8)
    ref = text(body,"binding_ref",minimum=5)
    year = integer(body,"published_year",1900,2099)
    if prior:
        previous = source(conn,key)
        if previous["withdrawn"] or previous["head_revision"]!=prior:
            fail("Evidence source moved or has been withdrawn","source_moved",409)
        if (previous["authority"],previous["source_kind"],previous["locale"])!=(authority,kind,locale):
            fail("Revisions cannot change attribution or language","source_identity",409)
        conn.execute("UPDATE evidence_sources SET head_revision=? WHERE source=?",(prior+1,key))
    else:
        conn.execute("INSERT INTO evidence_sources VALUES(?,?,?,1,0,NULL)",(key,authority,kind))
    conn.execute("INSERT INTO evidence_revisions VALUES(?,?,?,?,?,?)",(key,prior+1,name,ref,locale,year))
    return source(conn,key)


def retract_source(conn,body,role=None):
    key = code(body,"source")
    revision = integer(body,"expected_revision",1,1000000)
    reference = text(body,"reason",minimum=12)
    item = source(conn,key)
    if item["head_revision"]!=revision or item["withdrawn"]:
        fail("The source revision is no longer open to withdrawal","source_moved",409)
    conn.execute("UPDATE evidence_sources SET withdrawn=1,withdrawal_note=? WHERE source=?",(reference,key))
    return {"source":key,"source_revision":revision,"withdrawal_note":reference,"state":"withdrawn"}


def add_attestation(conn,body,role=None):
    key,ref = code(body,"claim"),code(body,"source")
    version = integer(body,"source_revision",1,1000000)
    record = claim(conn,key)
    item = source(conn,ref,version)
    if record["state"]=="withdrawn":
        fail("Withdrawn claims cannot receive fresh citations","claim_withdrawn",409)
    if item["withdrawn"] or item["head_revision"]!=version:
        fail("Only a current, nonwithdrawn edition may support a claim","source_moved",409)
    if item["locale"]!=record["locale"]:
        fail("Citation must quote usage in the claim's own language","citation_language",409)
    stance = enum(body,"stance",("supports","objects"))
    page = text(body,"page_label",maximum=30)
    quotation = text(body,"excerpt",minimum=8,maximum=280)
    note = text(body,"reviewer_note",minimum=8)
    conn.execute("INSERT INTO alignment_attestations VALUES(?,?,?,?,?,?,?)",
                 (key,ref,version,stance,page,quotation,note))
    return {"claim":key,"source":ref,"source_revision":version,"stance":stance,"page_label":page}


def active_citations(conn,key):
    return [dict(row) for row in conn.execute(
        "SELECT a.*,s.authority,s.source_kind,r.binding_ref,r.name FROM alignment_attestations a "
        "JOIN evidence_sources s USING(source) JOIN evidence_revisions r ON r.source=a.source "
        "AND r.revision=a.source_revision WHERE claim=? AND s.withdrawn=0 AND s.head_revision=a.source_revision "
        "ORDER BY s.authority,a.source",
        (key,),
    )]


def summarize(citations):
    by_authority = defaultdict(dict)
    for quote in citations:
        group = by_authority[quote["authority"]]
        side = quote["stance"]
        score = WEIGHTS[quote["source_kind"]]
        if side not in group or group[side][0] < score:
            group[side] = (score,quote)
    support,opposition,conflicts = [],[],[]
    for authority,sides in sorted(by_authority.items()):
        if "objects" in sides and "supports" in sides:
            conflicts.append(authority)
        if "objects" in sides:
            opposition.append(sides["objects"])
        else:
            support.append(sides["supports"])
    return support,opposition,conflicts


def assess(conn,key):
    alignment = claim(conn,key)
    citations = active_citations(conn,key)
    support,opposition,conflicts = summarize(citations)
    score = sum(weight for weight,_ in support)-sum(weight for weight,_ in opposition)
    defects = []
    if alignment["state"]=="withdrawn":
        defects.append("claim_withdrawn")
    try:
        require_current(conn,alignment["defect"],alignment["defect_revision"])
    except BusinessError as error:
        defects.append(error.code)
    if len(support)<2:
        defects.append("independent_sources_insufficient")
    if score<5:
        defects.append("net_evidence_insufficient")
    if opposition and max(weight for weight,_ in opposition)>=4:
        defects.append("authoritative_dissent")
    if conflicts:
        defects.append("same_authority_inconsistent")
    return {"claim":key,"eligible":not defects,"issues":defects,"score":score,
            "proof_digest":digest({"claim":key,"sense":alignment["defect_revision"],"evidence":citations}),
            "citations":citations,"supporting_authorities":[q["authority"] for _,q in support],
            "opposing_authorities":[q["authority"] for _,q in opposition]}


def inspect(conn,body,role=None):
    return assess(conn,code(body,"claim"))


def decide(conn,body,role=None):
    key = code(body,"claim")
    expected = integer(body,"expected_decision",0,1000000)
    proof = text(body,"expected_digest",minimum=64,maximum=64)
    reference = text(body,"decision_reference",minimum=8)
    item = claim(conn,key)
    if item["decision_version"]!=expected:
        fail("Another curator already made a decision","decision_moved",409)
    result = assess(conn,key)
    if proof!=result["proof_digest"]:
        fail("Supporting material changed after the review","evidence_digest_changed",409)
    if not result["eligible"]:
        fail("Adjudication blocked: "+", ".join(result["issues"]),"proof_ineligible",409)
    conn.execute(
        "UPDATE translation_claims SET state='approved',decision_version=?,decision_digest=?,decision_reference=? "
        "WHERE claim=?",(expected+1,proof,reference,key),
    )
    return {"decision":claim(conn,key),"score":result["score"],"supporting_authorities":result["supporting_authorities"]}


def current_proof(conn,item):
    if item["state"]!="approved":
        return None
    result = assess(conn,item["claim"])
    if not result["eligible"] or result["proof_digest"]!=item["decision_digest"]:
        return None
    return result
