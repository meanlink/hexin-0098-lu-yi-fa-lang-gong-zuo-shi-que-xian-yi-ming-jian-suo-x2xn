"""Archive scope, caption rendering and inspection versions."""
from domain import seed, specimens
from runtime.errors import BusinessError
from tests.support import AtlasTest


class SpecimenTests(AtlasTest):
    def test_public_caption_requires_exact_target_language(self):
        self.assertFalse(specimens.aligned_plates(self.conn,"FLAKE",1,"fr",5))
        chinese = specimens.aligned_plates(self.conn,"FLAKE",1,"zh",5)
        self.assertEqual(chinese[0]["locale"],"zh")

    def test_new_inspection_does_not_reuse_old_signed_caption(self):
        specs = seed.fixture_specimen(expected_revision=1,observation="New section shows a narrower fracture.")
        self.assertEqual(specimens.record_plate(self.conn,specs)["revision"],2)
        self.assertEqual(specimens.aligned_plates(self.conn,"PIN",1,"fr",5),[])
        self.assertEqual(specimens.inspect_plate(self.conn,{"plate":"PLATE-PIN-17"})["captions"],[])

    def test_caption_edits_require_new_approval(self):
        edited = specimens.write_caption(self.conn,{"plate":"PLATE-PIN-17","specimen_revision":1,
            "locale":"fr","expected_caption":1,"curator":"CURATOR-NEW","caption":"Deux cavités petites sur cuivre."})
        self.assertEqual(edited["draft_revision"],2)
        self.assertFalse(specimens.aligned_plates(self.conn,"PIN",1,"fr",5))

    def test_caption_review_rejects_different_curator(self):
        with self.assertRaisesRegex(BusinessError,"caption curator"):
            specimens.approve_caption(self.conn,{"plate":"PLATE-PIN-17","specimen_revision":1,
                "locale":"fr","expected_caption":1,"curator":"CURATOR-OTHER"})

    def test_image_accession_is_immutable(self):
        with self.assertRaisesRegex(BusinessError,"metadata are immutable"):
            specimens.record_plate(self.conn,seed.fixture_specimen(expected_revision=1,image_ref="SCOPE-B13"))

    def test_void_requires_measured_depth(self):
        with self.assertRaisesRegex(BusinessError,"nonzero depth"):
            specimens.record_plate(self.conn,seed.fixture_specimen(expected_revision=1,depth_microns=0))

    def test_hidden_plate_no_longer_supplies_target_caption(self):
        specimens.hide_plate(self.conn,{"plate":"PLATE-PIN-17","expected_revision":1,"reason":"Storage accession entered incorrectly"})
        self.assertFalse(specimens.aligned_plates(self.conn,"PIN",1,"fr",5))
