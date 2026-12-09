"""Live lexicon generation, multilingual proof and quarantine handling."""
from domain import editions, evidence, lexemes, search, seed
from runtime.errors import BusinessError
from tests.support import AtlasTest


class SearchTests(AtlasTest):
    def test_french_apostrophe_lookup_returns_chinese_caption(self):
        result = search.cross_lookup(self.conn,seed.request("french",source_locale="fr",target_locale="zh"))
        match = result["matches"][0]
        self.assertEqual(match["source"]["claim"],"FR-PIN")
        self.assertEqual(match["target"]["claim"],"ZH-PIN")
        self.assertEqual(match["specimens"][0]["plate"],"PLATE-PIN-17")
        self.assertTrue(all(item["authority"] for item in match["source"]["proof"]))

    def test_polysemous_pit_requires_context(self):
        generic = search.cross_lookup(self.conn,seed.request("pit"))
        self.assertEqual(generic["matches"][0]["state"],"context_required")
        copper = search.cross_lookup(self.conn,seed.request("pit",material="copper"))
        steel = search.cross_lookup(self.conn,seed.request("pit",material="steel"))
        self.assertEqual([copper["matches"][0]["defect"],steel["matches"][0]["defect"]],["PIN","BLOW"])

    def test_withdrawn_long_phrase_cannot_fall_back_to_nested_word(self):
        lexemes.withdraw(self.conn,{"claim":"EN-NEEDLE","expected_decision":1,"reason":"Reprint used a rejected translation"})
        seed.publish(self.conn,"SAFE-ATLAS")
        result = search.cross_lookup(self.conn,seed.request(material="copper"))
        self.assertEqual(len(result["matches"]),1)
        match = result["matches"][0]
        self.assertEqual({k:match[k] for k in ("term","start_token","end_token","state")},
                         {"term":"needle hole","start_token":0,"end_token":2,
                          "state":"translation_quarantined"})

    def test_target_source_withdrawal_hides_cross_language_caption(self):
        evidence.retract_source(self.conn,{"source":"FR-H","expected_revision":1,"reason":"French edition rights waived for reissue"})
        result = search.cross_lookup(self.conn,seed.request(material="copper"))
        match = result["matches"][0]
        self.assertEqual(match["state"],"aligned_term_unavailable")
        self.assertNotIn("specimens",match)

    def test_signed_plan_is_rejected_after_fresh_publication(self):
        proof = editions.draft(self.conn)
        seed.publish(self.conn,"EDITION-B")
        with self.assertRaisesRegex(BusinessError,"released in the meantime"):
            editions.publish(self.conn,{"release_name":"EDITION-C","expected_generation":1,
                                        "expected_digest":proof["digest"],"signed_reference":"ARCHIVE-SIGN"})

    def test_wrong_cached_generation_returns_new_stamp_without_old_content(self):
        seed.publish(self.conn,"EDITION-B")
        result = search.cross_lookup(self.conn,seed.request(expected_generation=1))
        self.assertEqual(result["state"],"generation_changed")
        self.assertEqual(result["generation"],2)
        self.assertFalse(result["matches"])

    def test_correction_must_be_in_published_lexicon(self):
        lexemes.withdraw(self.conn,{"claim":"EN-NEEDLE","expected_decision":1,"reason":"Origination confirmed a steel crater"})
        lexemes.propose(self.conn,seed.phrase_body("EN-CORRECTED","en","needle hole","BLOW",supersedes="EN-NEEDLE"))
        for suffix in ("H","C"):
            evidence.add_attestation(self.conn,seed.citation("EN-CORRECTED","en","needle hole",suffix))
        seed.approve(self.conn,"EN-CORRECTED")
        self.assertEqual(search.cross_lookup(self.conn,seed.request())["matches"][0]["state"],"translation_quarantined")
        seed.publish(self.conn,"CORRECTED")
        self.assertEqual(search.cross_lookup(self.conn,seed.request())["matches"][0]["defect"],"BLOW")

    def test_background_watch_lists_drift_without_releasing_generation(self):
        evidence.retract_source(self.conn,{"source":"EN-H","expected_revision":1,"reason":"Source proof withdrew publication permission"})
        editions.monitor_release(self.conn)
        queue = editions.review_flags(self.conn,{})
        state = {flag["claim"]:flag["reason"] for flag in queue["flagged"]}
        self.assertEqual(state["EN-NEEDLE"],"evidence_changed")
        self.assertNotIn("FR-PIN",state)
        self.assertEqual(queue["generation"],1)

    def test_dirty_language_has_no_hidden_fallback(self):
        result = search.cross_lookup(self.conn,seed.request("dirty"))
        self.assertEqual(result["state"],"no_terms")
