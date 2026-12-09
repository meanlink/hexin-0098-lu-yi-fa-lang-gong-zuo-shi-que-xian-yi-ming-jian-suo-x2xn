"""Defect family and sense revisions."""
from domain import seed, taxonomy
from runtime.errors import BusinessError
from tests.support import AtlasTest


class TaxonomyTests(AtlasTest):
    def test_material_and_phase_filters_distinguish_two_voids(self):
        result = taxonomy.browse(self.conn,{"root_material":"steel","phase":"firing"})
        self.assertEqual([defect["defect"] for defect in result["defects"]],["BLOW"])

    def test_material_change_requires_a_new_defect_sense(self):
        exemplar = seed.fixture_defect(expected_revision=1,root_material="steel")
        with self.assertRaisesRegex(BusinessError,"needs a new sense code"):
            taxonomy.record(self.conn,exemplar)

    def test_historical_sense_stays_visible_to_curator_only(self):
        item = taxonomy.record(self.conn,seed.fixture_defect(expected_revision=1,safety_note="Retain the witness plate."))
        self.assertEqual(item["revision"],2)
        with self.assertRaisesRegex(BusinessError,"changed to revision 2"):
            taxonomy.lookup(self.conn,{"defect":"PIN","revision":1},"viewer")
        self.assertEqual(taxonomy.lookup(self.conn,{"defect":"PIN","revision":1},"operator")["revision"],1)

    def test_retired_sense_leaves_public_browse(self):
        taxonomy.retire(self.conn,{"defect":"PIN","expected_revision":1,"reason":"Microscope panel withdrew classification"})
        results = taxonomy.browse(self.conn,{"family":"void"})
        self.assertEqual([defect["defect"] for defect in results["defects"]],["BLOW"])
        self.assertIn("withdrew",taxonomy.current(self.conn,"PIN")["retirement_reason"])

    def test_signature_cannot_duplicate_distinction(self):
        with self.assertRaisesRegex(BusinessError,"look-alike"):
            taxonomy.record(self.conn,seed.fixture_defect(
                expected_revision=1,visible_signature="Identical features",differentiator="IDENTICAL FEATURES",
            ))

    def test_lookalikes_are_explained_by_observed_features(self):
        first = taxonomy.compare_observations(self.conn,{"defect":"PIN"})["lookalikes"][0]
        self.assertEqual(first["defect"],"BLOW")
        self.assertEqual(first["signals"],{"family":2,"stage":2,"substrate":0})
