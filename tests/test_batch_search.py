"""Batch entry point: one shared snapshot serves 120 descriptions within the SLO."""
import time

from domain import search, seed
from tests.support import AtlasTest

P95_LIMIT_MS = 800
BATCH_SIZE = 120


class BatchSearchTests(AtlasTest):
    def batch_body(self):
        sentences = [
            "铜胎 42 微米的 pit，孔缘无隆起",
            "钢胎标本见深凹坑，边缘形成明显隆缘",
            "a pit on copper with a nonraised edge",
            "deep pit in the steel coupon",
            "蓝釉中的针孔",
            "needle hole on the rim",
            "trou d’épingle sur cuivre",
            "silver leaf flaking during cooling",
        ]
        items = [{"query": sentences[i % len(sentences)]} for i in range(BATCH_SIZE)]
        return {"source_locale": "en", "target_locale": "fr", "queries": items}

    def test_batch_serves_120_descriptions_against_one_snapshot(self):
        result = search.batch_lookup(self.conn, self.batch_body())
        self.assertEqual(result["state"], "batch_results")
        self.assertEqual(result["submitted"], BATCH_SIZE)
        self.assertEqual(len(result["results"]), BATCH_SIZE)
        self.assertTrue(all(item["generation"] == result["generation"] for item in result["results"]))

    def test_batch_p95_meets_800ms(self):
        # Warm the caches so the percentile measures steady-state per-item cost.
        search.batch_lookup(self.conn, self.batch_body())
        timings = []
        for _ in range(20):
            start = time.perf_counter()
            search.batch_lookup(self.conn, self.batch_body())
            timings.append((time.perf_counter() - start) * 1000)
        ordered = sorted(timings)
        p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
        self.assertLessEqual(p95, P95_LIMIT_MS, f"p95={p95:.1f}ms exceeded {P95_LIMIT_MS}ms")

    def test_batch_rejects_more_than_120_items(self):
        from runtime.errors import BusinessError
        body = self.batch_body()
        body["queries"].append({"query": "one too many"})
        with self.assertRaises(BusinessError):
            search.batch_lookup(self.conn, body)

    def test_batch_validates_item_shape(self):
        from runtime.errors import BusinessError
        body = {"source_locale": "en", "target_locale": "fr", "queries": [{"nope": "x"}]}
        with self.assertRaises(BusinessError):
            search.batch_lookup(self.conn, body)

    def test_single_and_batch_entries_agree_on_matching(self):
        single = search.cross_lookup(
            self.conn, {"query": "a pit on copper", "source_locale": "en", "target_locale": "fr"})
        batched = search.batch_lookup(
            self.conn, {"source_locale": "en", "target_locale": "fr",
                        "queries": [{"query": "a pit on copper"}]})
        self.assertEqual(single["matches"][0]["defect"],
                         batched["results"][0]["matches"][0]["defect"])
        self.assertEqual(single["generation"], batched["generation"])
