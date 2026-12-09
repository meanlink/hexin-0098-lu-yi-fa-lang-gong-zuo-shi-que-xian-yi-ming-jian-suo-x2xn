"""Sentence-level lookup: substrate and defect written in one microscopy sentence."""
from domain import search, seed
from tests.support import AtlasTest


class SentenceSearchTests(AtlasTest):
    def test_sentence_naming_copper_resolves_pit_without_separate_material(self):
        # The object word "pit" is an English entry; the Chinese clause "铜胎" in the
        # same sentence supplies the copper substrate that disambiguates it.
        body = {"query": "铜胎 42 微米的 pit，孔缘无隆起",
                "source_locale": "en", "target_locale": "en"}
        result = search.cross_lookup(self.conn, body)
        match = result["matches"][0]
        self.assertEqual(match["state"], "matched")
        self.assertEqual(match["defect"], "PIN")
        self.assertTrue(
            match["context_inferred"]["material"]
            and result["context"]["material"] == "copper"
        )

    def test_english_sentence_with_copper_resolves_pit_to_pinhole(self):
        body = {"query": "a 42 micron pit on copper with a nonraised edge",
                "source_locale": "en", "target_locale": "zh"}
        match = search.cross_lookup(self.conn, body)["matches"][0]
        self.assertEqual(match["defect"], "PIN")
        self.assertEqual(match["target"]["printed_term"], "针孔")

    def test_steel_sentence_resolves_pit_to_deep_blow_hole(self):
        body = {"query": "deep pit in the steel coupon with a raised rim",
                "source_locale": "en", "target_locale": "zh"}
        match = search.cross_lookup(self.conn, body)["matches"][0]
        self.assertEqual(match["defect"], "BLOW")

    def test_bare_pit_without_substrate_still_requires_completion(self):
        result = search.cross_lookup(self.conn, seed.request("pit"))
        self.assertEqual(result["matches"][0]["state"], "context_required")
        self.assertEqual(result["context"]["material"], "any")

    def test_explicit_material_overrides_inferred_sentence_context(self):
        body = {"query": "pit on copper", "source_locale": "en",
                "target_locale": "zh", "material": "steel"}
        match = search.cross_lookup(self.conn, body)["matches"][0]
        self.assertEqual(match["defect"], "BLOW")
        self.assertFalse(match["context_inferred"]["material"])

    def test_chinese_term_matches_inside_a_longer_sentence_run(self):
        body = {"query": "蓝釉中的针孔需要复核", "source_locale": "zh", "target_locale": "fr"}
        match = search.cross_lookup(self.conn, body)["matches"][0]
        self.assertEqual(match["source"]["claim"], "ZH-PIN")
        self.assertEqual(match["term"], "针孔")
        self.assertEqual(match["state"], "matched")

    def test_specimen_carries_signed_revision_and_generation_for_warehouse_check(self):
        body = {"query": "针孔", "source_locale": "zh", "target_locale": "fr"}
        result = search.cross_lookup(self.conn, body)
        match = result["matches"][0]
        plate = next(item for item in match["specimens"] if item["plate"] == "PLATE-PIN-17")
        self.assertEqual(plate["lexicon_generation"], result["generation"])
        self.assertEqual(plate["caption_signed_revision"], plate["caption_revision"])
        self.assertEqual(plate["depth_microns"], 42)

    def test_substrate_phrase_in_french_sentence_is_recognised(self):
        body = {"query": "trou d’épingle sur cuivre", "source_locale": "fr",
                "target_locale": "zh", "material": "copper"}
        match = search.cross_lookup(self.conn, body)["matches"][0]
        self.assertEqual(match["defect"], "PIN")
