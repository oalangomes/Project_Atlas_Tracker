import unittest

from tests.sports_domain_cases import assert_product, collect_domain_facts


class ProductOracleTests(unittest.TestCase):
    def test_two_wrong_readers(self):
        wrong = {"games": 3, "minutes": 367}
        with self.assertRaisesRegex(AssertionError, "fixture oracle"):
            assert_product(self, wrong, wrong, {"games": 3, "minutes": 277})

    def test_answers_must_preserve_public_order_and_types(self):
        for changed in ([{"id": 8}, {"id": 7}], [{"id": 7.0}, {"id": 8}]):
            with self.subTest(changed=changed), self.assertRaisesRegex(AssertionError, "disagree"):
                ordered = [{"id": 7}, {"id": 8}]
                assert_product(self, ordered, changed, ordered)

    def test_rejects_repeated_item_across_pages(self):
        with self.assertRaisesRegex(ValueError, "duplicate_key"):
            collect_domain_facts([{"item_id": "ranking:7"}, {"item_id": "ranking:7"}])
