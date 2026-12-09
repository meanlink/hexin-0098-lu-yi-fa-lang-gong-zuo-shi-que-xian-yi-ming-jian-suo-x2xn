"""Install credited, fictional specimen documentation and replay a curator change."""
import json
from pathlib import Path

from domain import editions, evidence, lexemes, search, specimens, taxonomy

DIRECTORY = Path(__file__).resolve().parents[1]/"fixtures"
SENSES = {
    "PIN":{"family":"void","phase":"firing","root_material":"copper","severity":1,
           "visible_signature":"Fine vertical pit with a nonraised edge.",
           "differentiator":"Compared with a crater, the entrance is narrower and has no lifted lip.",
           "safety_note":"Record the bloom under reflected light before deciding whether to polish.",
           "sample_treatment":"Retain one copper cross-section unpolished."},
    "BLOW":{"family":"void","phase":"firing","root_material":"steel","severity":2,
            "visible_signature":"Surface depression accompanied by a raised edge.",
            "differentiator":"An enlarged opening and lifted lip distinguish it from a pinhole.",
            "safety_note":"Log bare steel at the pore base before reworking the sample.",
            "sample_treatment":"Retain failed steel coupon with the batch ticket."},
    "FLAKE":{"family":"separation","phase":"cooling","root_material":"silver","severity":3,
             "visible_signature":"Thin sheets lift along the metal coating interface.",
             "differentiator":"A detached sheet exposes intact substrate away from any circular pore.",
             "safety_note":"Store dry and contain discarded fragments in the specimen envelope.",
             "sample_treatment":"Photograph both intact and detached edges."},
}
TERMS = {
    "EN-NEEDLE":("en","needle hole","PIN","any"),
    "EN-HOLE":("en","hole","PIN","copper"),
    "EN-PIN":("en","pinhole","PIN","any"),
    "EN-PIT-C":("en","pit","PIN","copper"),
    "EN-PIT-S":("en","pit","BLOW","steel"),
    "FR-PIN":("fr","trou d’épingle","PIN","any"),
    "ZH-PIN":("zh","针孔","PIN","any"),
    "EN-BLOW":("en","blow hole","BLOW","steel"),
    "FR-BLOW":("fr","cratère profond","BLOW","steel"),
    "ZH-BLOW":("zh","深凹坑","BLOW","steel"),
    "EN-FLAKE":("en","flaking","FLAKE","silver"),
    "ZH-FLAKE":("zh","剥离","FLAKE","silver"),
}
EXCERPTS = {
    "en":"{term} is listed beside the comparative microscope photograph.",
    "fr":"La légende indique « {term} » à côté du cliché comparatif.",
    "zh":"图谱将“{term}”标在相邻的对照显微照片中。",
}


def load_fixture(name):
    return json.loads((DIRECTORY/name).read_text(encoding="utf-8"))


def fixture_defect(key="PIN", **overrides):
    return {"defect":key,"expected_revision":0,**SENSES[key],**overrides}


def fixture_specimen(key="PLATE-PIN-17", **overrides):
    workshop = load_fixture("workshop.json")
    row = next(plate for plate in workshop["specimens"] if plate["plate"]==key)
    values = {field:value for field,value in row.items() if field!="captions"}
    return {"expected_revision":0,"defect_revision":1,"inspected_on":workshop["observed"],**values,**overrides}


def phrase_body(key, locale, term, defect, **overrides):
    return {"claim":key,"locale":locale,"term":term,"defect":defect,"defect_revision":1,
            "claim_note":"Compared terminology against the inspected plate.",**overrides}


def fixture_source(locale, suffix, *, authority, source_kind, published_year=2026, **overrides):
    key = f"{locale.upper()}-{suffix}"
    return {"source":key,"locale":locale,"authority":authority,"source_kind":source_kind,
            "name":f"Surface defects {locale.upper()} edition {suffix}","binding_ref":f"ATELIER-{key}",
            "expected_revision":0,"published_year":published_year,**overrides}


def citation(key, locale, term, suffix, **overrides):
    return {"claim":key,"source":f"{locale.upper()}-{suffix}","source_revision":1,"stance":"supports",
            "page_label":"plate 13","excerpt":EXCERPTS[locale].format(term=term),
            "reviewer_note":"Caption and defect cross section are keyed.",**overrides}


def approve(conn,key):
    proof = evidence.assess(conn,key)
    claim = lexemes.claim(conn,key)
    return evidence.decide(conn,{"claim":key,"expected_decision":claim["decision_version"],
        "expected_digest":proof["proof_digest"],"decision_reference":"CURATOR-ATLAS-13"})


def publish(conn,key):
    manifest = editions.draft(conn)
    return editions.publish(conn,{"release_name":key,"expected_generation":manifest["expected_generation"],
        "expected_digest":manifest["digest"],"signed_reference":"ARCHIVE-ATLAS-SIGN"})


def seed(conn):
    workshop = load_fixture("workshop.json")
    if editions.head(conn) is None:
        for key in SENSES:
            taxonomy.record(conn,fixture_defect(key))
        for asset in workshop["specimens"]:
            plate = asset["plate"]
            specimens.record_plate(conn,fixture_specimen(plate))
            for locale,caption in asset["captions"].items():
                payload = {"plate":plate,"locale":locale,"caption":caption,"specimen_revision":1,
                           "curator":"CURATOR-NORTH","expected_caption":0}
                specimens.write_caption(conn,payload)
                specimens.approve_caption(conn,{**payload,"expected_caption":1})
        for locale in ("en","fr","zh"):
            for source in workshop["references"]:
                evidence.register_source(conn,fixture_source(locale,**source))
        for key,(locale,term,sense,material) in TERMS.items():
            lexemes.propose(conn,phrase_body(key,locale,term,sense,material=material))
            for suffix in ("H","C"):
                evidence.add_attestation(conn,citation(key,locale,term,suffix))
            approve(conn,key)
        publish(conn,"SPRING-ATLAS")
    return {"studio":workshop["atelier"],"specimen_reference_date":workshop["observed"]}


def request(case="pin",**overrides):
    return {"query":load_fixture("queries.json")[case],"source_locale":"en","target_locale":"fr",**overrides}


def demo(conn):
    good = search.cross_lookup(conn,request("pin",material="copper"))
    ambiguous = search.cross_lookup(conn,request("pit"))
    explained = search.cross_lookup(conn,request("pit",material="steel"))
    lexemes.withdraw(conn,{"claim":"EN-NEEDLE","expected_decision":1,"reason":"Misprinted wording in shipping worksheet"})
    dirty = search.cross_lookup(conn,request("pin",material="copper"))
    return {"aligned":good,"two_possible_senses":ambiguous,"with_substrate":explained,"after_withdrawal":dirty}
