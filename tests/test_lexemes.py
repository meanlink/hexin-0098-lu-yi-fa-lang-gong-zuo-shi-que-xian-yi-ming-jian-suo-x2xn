"""Locale, context and correction-lineage constraints."""
from domain import lexemes, seed
from runtime.errors import BusinessError
from tests.support import AtlasTest


class LexemeTests(AtlasTest):
    def test_accents_retained_while_apostrophe_forms_match(self):
        self.assertEqual(lexemes.normalize("TROU D'ÉPINGLE","fr"),"trou d épingle")
        self.assertEqual(lexemes.normalize("trou d’épingle","fr"),"trou d épingle")
        self.assertNotEqual(lexemes.normalize("Trou d'epingle","fr"),"trou d épingle")

    def test_translation_in_wrong_script_is_not_a_hypothesis(self):
        with self.assertRaisesRegex(BusinessError,"script"):
            lexemes.propose(self.conn,seed.phrase_body("BAD-EN","en","针孔","PIN"))

    def test_scope_must_intersect_substrate_of_classified_sense(self):
        with self.assertRaisesRegex(BusinessError,"substrate"):
            lexemes.propose(self.conn,seed.phrase_body("BAD-EN","en","small pore","PIN",material="steel"))

    def test_context_can_retain_distinct_locale_variant(self):
        choice = lexemes.rivals(self.conn,{"locale":"en","term":"pit","material":"steel"})
        self.assertEqual([option["record"]["claim"] for option in choice["claims"]],["EN-PIT-S"])

    def test_correction_for_active_claim_is_rejected(self):
        with self.assertRaisesRegex(BusinessError,"recording its withdrawal"):
            lexemes.propose(self.conn,seed.phrase_body("NEW-NEEDLE","en","needle hole","BLOW",supersedes="EN-NEEDLE"))

    def test_correction_keeps_quarantined_spelling_and_locale(self):
        lexemes.withdraw(self.conn,{"claim":"EN-NEEDLE","expected_decision":1,"reason":"Witness page used wrong term"})
        with self.assertRaisesRegex(BusinessError,"same spelling"):
            lexemes.propose(self.conn,seed.phrase_body("NEW-NEEDLE","en","needle depression","BLOW",supersedes="EN-NEEDLE"))

    def test_lineage_keeps_withdrawal_reason_during_new_review(self):
        lexemes.withdraw(self.conn,{"claim":"EN-NEEDLE","expected_decision":1,"reason":"Witness page used wrong term"})
        lexemes.propose(self.conn,seed.phrase_body("NEW-NEEDLE","en","needle hole","BLOW",supersedes="EN-NEEDLE"))
        self.assertEqual(lexemes.review_lineage(self.conn,{"claim":"NEW-NEEDLE"})["superseded"][0]["reason"],
                         "Witness page used wrong term")
