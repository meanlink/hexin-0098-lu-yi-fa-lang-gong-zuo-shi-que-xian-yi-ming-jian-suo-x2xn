"""Independent attribution, evidence disputes and stale signatures."""
from domain import evidence, lexemes, seed
from runtime.errors import BusinessError
from tests.support import AtlasTest


class EvidenceTests(AtlasTest):
    def extra_source(self, authority="ARCHIVE-THIRD", kind="handbook"):
        return evidence.register_source(self.conn,seed.fixture_source("en","EXTRA",authority=authority,source_kind=kind))

    def test_two_catalogue_rows_by_same_authority_do_not_count_twice(self):
        lexemes.propose(self.conn,seed.phrase_body("EN-TRIAL","en","micro perforation","PIN"))
        self.extra_source("FIRING-LAB","catalogue")
        for suffix in ("H","EXTRA"):
            evidence.add_attestation(self.conn,seed.citation("EN-TRIAL","en","micro perforation",suffix))
        proof = evidence.assess(self.conn,"EN-TRIAL")
        self.assertFalse(proof["eligible"])
        self.assertEqual(proof["supporting_authorities"],["FIRING-LAB"])

    def test_handbook_dissent_blocks_low_risk_reapproval(self):
        self.extra_source()
        evidence.add_attestation(self.conn,seed.citation("EN-PIN","en","pinhole","EXTRA",stance="objects"))
        proof = evidence.assess(self.conn,"EN-PIN")
        self.assertIn("authoritative_dissent",proof["issues"])
        with self.assertRaisesRegex(BusinessError,"authoritative_dissent"):
            seed.approve(self.conn,"EN-PIN")

    def test_new_source_edition_invalidates_old_proof(self):
        original = evidence.assess(self.conn,"EN-PIN")
        evidence.register_source(self.conn,seed.fixture_source("en","H",authority="FIRING-LAB",source_kind="handbook",
            expected_revision=1,binding_ref="EDITION-REVISED-09"))
        current = evidence.assess(self.conn,"EN-PIN")
        self.assertNotEqual(original["proof_digest"],current["proof_digest"])
        self.assertEqual(current["supporting_authorities"],["OBJECT-ROOM"])

    def test_same_authority_inconsistency_remains_visible(self):
        self.extra_source("FIRING-LAB","workshop")
        evidence.add_attestation(self.conn,seed.citation("EN-PIN","en","pinhole","EXTRA",stance="objects"))
        self.assertIn("same_authority_inconsistent",evidence.assess(self.conn,"EN-PIN")["issues"])

    def test_citation_must_be_in_source_term_language(self):
        with self.assertRaisesRegex(BusinessError,"own language"):
            evidence.add_attestation(self.conn,seed.citation("EN-PIN","fr","pinhole","H"))

    def test_retraction_record_prevents_old_citation_reactivation(self):
        evidence.retract_source(self.conn,{"source":"EN-H","expected_revision":1,"reason":"Language edition withdrawn after inspection"})
        item = evidence.source(self.conn,"EN-H",1)
        self.assertTrue(item["withdrawn"])
        self.assertIn("withdrawn",item["withdrawal_note"])
        with self.assertRaisesRegex(BusinessError,"Only a current"):
            evidence.add_attestation(self.conn,seed.citation("EN-PIN","en","pinhole","H"))

    def test_review_digest_rejects_evidence_change_between_steps(self):
        original = evidence.assess(self.conn,"EN-PIN")
        self.extra_source(kind="workshop")
        evidence.add_attestation(self.conn,seed.citation("EN-PIN","en","pinhole","EXTRA"))
        with self.assertRaisesRegex(BusinessError,"changed after"):
            evidence.decide(self.conn,{"claim":"EN-PIN","expected_decision":1,"expected_digest":original["proof_digest"],
                                       "decision_reference":"APPROVAL-12"})
