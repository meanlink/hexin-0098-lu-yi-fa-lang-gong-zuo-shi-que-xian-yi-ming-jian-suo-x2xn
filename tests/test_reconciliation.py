"""Refused renderings are attested in an append-only ledger without losing review history."""
from domain import evidence, lexemes, reconciliation, search, seed, specimens
from tests.support import AtlasTest


class ReconciliationTests(AtlasTest):
    def search(self, **overrides):
        return search.cross_lookup(self.conn, seed.request(material="copper", **overrides))

    def test_withdrawn_translation_refusal_is_ledgered_with_reason(self):
        lexemes.withdraw(self.conn, {"claim": "EN-NEEDLE", "expected_decision": 1,
                                     "reason": "Reprint used a rejected translation"})
        seed.publish(self.conn, "SAFE-ATLAS")
        self.search()
        ledger = reconciliation.review_ledger(self.conn, {"subject_ref": "EN-NEEDLE"})
        self.assertEqual(ledger["count"], 1)
        entry = ledger["entries"][0]
        self.assertEqual(entry["subject_kind"], "translation_claim")
        self.assertEqual(entry["reason"], "claim_withdrawn")
        self.assertEqual(entry["locale"], "en")

    def test_source_retraction_ledgered_as_evidence_change(self):
        evidence.retract_source(self.conn, {"source": "EN-H", "expected_revision": 1,
                                            "reason": "Handbook permission withdrawn"})
        seed.publish(self.conn, "NEXT")
        self.search()
        refs = {e["subject_ref"]: e["reason"]
                for e in reconciliation.review_ledger(self.conn, {})["entries"]}
        self.assertEqual(refs["EN-NEEDLE"], "evidence_changed")

    def test_repeated_refusals_keep_one_immutable_row(self):
        lexemes.withdraw(self.conn, {"claim": "EN-NEEDLE", "expected_decision": 1,
                                     "reason": "Reprint used a rejected translation"})
        seed.publish(self.conn, "SAFE-ATLAS")
        self.search()
        first_id = reconciliation.review_ledger(self.conn, {"subject_ref": "EN-NEEDLE"})["entries"][0]["ledger_id"]
        self.search()
        entries = reconciliation.review_ledger(self.conn, {"subject_ref": "EN-NEEDLE"})["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["ledger_id"], first_id)

    def test_resigned_caption_refusal_is_ledgered_and_hidden_after_reapproval(self):
        specimens.write_caption(self.conn, {
            "plate": "PLATE-PIN-17", "specimen_revision": 1, "locale": "fr",
            "expected_caption": 1, "curator": "CURATOR-NEW",
            "caption": "Deux cavités petites sur cuivre émaillé."})
        # A query touching the French PIN pair loads specimens and attests the stale caption.
        search.cross_lookup(self.conn, {"query": "针孔", "source_locale": "zh", "target_locale": "fr"})
        refs = reconciliation.review_ledger(self.conn, {"subject_ref": "PLATE-PIN-17"})
        self.assertEqual(refs["entries"][0]["reason"], "caption_resigned")
        self.assertEqual(refs["entries"][0]["locale"], "fr")
        match = search.cross_lookup(
            self.conn, {"query": "针孔", "source_locale": "zh", "target_locale": "fr"})["matches"][0]
        self.assertNotIn("PLATE-PIN-17", [p["plate"] for p in match.get("specimens", [])])

    def test_hidden_plate_caption_refusal_is_ledgered(self):
        specimens.hide_plate(self.conn, {"plate": "PLATE-PIN-17", "expected_revision": 1,
                                         "reason": "Storage accession entered incorrectly"})
        search.cross_lookup(self.conn, {"query": "针孔", "source_locale": "zh", "target_locale": "fr"})
        reasons = {e["reason"] for e in
                   reconciliation.review_ledger(self.conn, {"subject_ref": "PLATE-PIN-17"})["entries"]}
        self.assertIn("plate_hidden", reasons)

    def test_ledger_rows_are_never_deleted_and_keep_distinct_digests(self):
        lexemes.withdraw(self.conn, {"claim": "EN-NEEDLE", "expected_decision": 1,
                                     "reason": "Reprint used a rejected translation"})
        seed.publish(self.conn, "SAFE-ATLAS")
        self.search()
        count = self.conn.execute("SELECT count(*) FROM reconciliation_ledger").fetchone()[0]
        digests = {row[0] for row in self.conn.execute("SELECT digest FROM reconciliation_ledger")}
        self.assertEqual(count, len(digests))
        self.assertGreaterEqual(count, 1)
        # The underlying withdrawn claim and its reason are retained for review.
        claim = lexemes.claim(self.conn, "EN-NEEDLE")
        self.assertEqual(claim["state"], "withdrawn")
        self.assertTrue(claim["withdrawal_reason"])

    def test_unavailable_target_equivalent_is_ledgered(self):
        # FLAKE has English and Chinese but no French adjudicated term.
        search.cross_lookup(self.conn, {"query": "flaking", "source_locale": "en",
                                        "target_locale": "fr", "material": "silver"})
        refs = reconciliation.review_ledger(self.conn, {"subject_ref": "EN-FLAKE"})
        self.assertEqual(refs["entries"][0]["reason"], "aligned_term_unavailable")
