"""Materialize the currently adjudicated lexicon as an immutable release."""
import time

from domain.evidence import current_proof, digest
from domain.fields import code, fail, integer, text


def head(conn):
    row = conn.execute("SELECT * FROM lexicon_releases ORDER BY generation DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def generation(conn):
    current = head(conn)
    return current["generation"] if current else 0


def draft(conn):
    base = generation(conn)
    selected,excluded = [],[]
    available = {}
    for raw in conn.execute("SELECT * FROM translation_claims WHERE state='approved' ORDER BY claim"):
        row = dict(raw)
        proof = current_proof(conn,row)
        if not proof:
            excluded.append({"claim":row["claim"],"reason":"proof_or_sense_stale"})
            continue
        selected.append({"claim":row["claim"],"decision":row["decision_version"],"digest":proof["proof_digest"],
                         "score":proof["score"],"locale":row["locale"],"defect":row["defect"],
                         "revision":row["defect_revision"]})
        available.setdefault((row["defect"],row["defect_revision"]),set()).add(row["locale"])
    paired = sorted(defect for (defect,_),langs in available.items() if len(langs)>1)
    seal = digest({"base":base,"entries":selected,"excluded":excluded})
    return {"expected_generation":base,"digest":seal,"entries":selected,"excluded":excluded,
            "paired_senses":paired,"releasable":bool(paired)}


def review_release(conn,body,role=None):
    return draft(conn)


def publish(conn,body,role=None):
    name = code(body,"release_name")
    expected = integer(body,"expected_generation",0,1000000)
    expected_digest = text(body,"expected_digest",minimum=64,maximum=64)
    signed = text(body,"signed_reference",minimum=8)
    manifest = draft(conn)
    if manifest["expected_generation"]!=expected:
        fail("Another lexicon was released in the meantime","release_advanced",409)
    if manifest["digest"]!=expected_digest:
        fail("Lexicon proof changed during final review","release_digest_changed",409)
    if not manifest["releasable"]:
        fail("No current sense is adjudicated in at least two languages","no_multilingual_sense",409)
    next_generation = expected+1
    conn.execute("INSERT INTO lexicon_releases VALUES(?,?,?,?,?)",
                 (next_generation,name,expected or None,expected_digest,signed))
    conn.executemany("INSERT INTO lexicon_entries VALUES(?,?,?,?,?)",
        ((next_generation,entry["claim"],entry["decision"],entry["digest"],entry["score"])
         for entry in manifest["entries"]))
    return {"release":head(conn),"entries":len(manifest["entries"]),"paired_senses":manifest["paired_senses"]}


def release_history(conn,body,role=None):
    return {"current":head(conn),"previous":[dict(row) for row in conn.execute(
        "SELECT r.generation,r.release_name,r.digest,count(e.claim) AS claim_count FROM lexicon_releases r "
        "JOIN lexicon_entries e USING(generation) GROUP BY r.generation ORDER BY r.generation DESC LIMIT 20"
    )]}


def stamps(conn, locale, *, ever=False):
    applies = "" if ever else "AND e.generation=?"
    current = generation(conn)
    args = (locale,) if ever else (locale,current)
    rows = conn.execute(
        "SELECT c.*, e.generation,e.claim_decision,e.proof_digest,e.source_score,r.root_material,r.phase "
        "FROM lexicon_entries e JOIN translation_claims c USING(claim) "
        "JOIN defect_revisions r ON r.defect=c.defect AND r.revision=c.defect_revision "
        "WHERE c.locale=? AND e.generation=(SELECT max(h.generation) FROM lexicon_entries h WHERE h.claim=e.claim) "
        f"{applies} ORDER BY c.lexeme,c.claim",args,
    )
    return [dict(row) for row in rows]


def checked(conn,row,current):
    if row["generation"]!=current:
        return None
    if row["claim_decision"]!=row["decision_version"] or row["proof_digest"]!=row["decision_digest"]:
        return None
    return current_proof(conn,row)


def review_flag(row,conn,current):
    if row['state']=='withdrawn':
        return 'claim_withdrawn'
    if row['claim_decision']!=row['decision_version'] or row['proof_digest']!=row['decision_digest']:
        return 'decision_moved'
    classification = conn.execute(
        'SELECT head_revision,retired FROM defect_heads WHERE defect=?',(row['defect'],),
    ).fetchone()
    if classification['retired'] or classification['head_revision']!=row['defect_revision']:
        return 'defect_revised'
    if checked(conn,row,current) is None:
        return 'evidence_changed'
    return None


def monitor_release(conn):
    current = generation(conn)
    if not current:
        return
    existing = {row['claim']:row['reason'] for row in conn.execute(
        'SELECT claim,reason FROM lexicon_review_flags WHERE generation=?',(current,),
    )}
    active = [row for language in ('en','fr','zh') for row in stamps(conn,language)]
    for row in active:
        reason = review_flag(row,conn,current)
        key = row['claim']
        if reason and existing.get(key)!=reason:
            conn.execute(
                'INSERT INTO lexicon_review_flags VALUES(?,?,?,?) ON CONFLICT(generation,claim) '
                'DO UPDATE SET reason=excluded.reason,seen_at=excluded.seen_at',
                (current,key,reason,int(time.time())),
            )
        elif not reason and key in existing:
            conn.execute('DELETE FROM lexicon_review_flags WHERE generation=? AND claim=?',(current,key))


def review_flags(conn,body,role=None):
    version = generation(conn)
    return {'generation':version,'flagged':[dict(row) for row in conn.execute(
        'SELECT claim,reason,seen_at FROM lexicon_review_flags WHERE generation=? ORDER BY claim',(version,),
    )]}
