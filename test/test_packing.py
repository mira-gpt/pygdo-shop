from gdotest.TestUtil import GDOTestCase
from gdo.shop.PackingService import PackingService
from decimal import Decimal


class PackingTest(GDOTestCase):
    def test_partial_pack_and_dispatch(self):
        self.assertEqual(1, PackingService.assign(3, 0, 0, 0, 2))
        self.assertEqual(1, PackingService.remaining(3, 0, 2, 0))
        self.assertEqual(0, PackingService.assign(3, 0, 2, 0, 1))
        self.assertEqual(0, PackingService.remaining(3, 0, 3, 0))

    def test_return_does_not_make_new_packing_work(self):
        # Return history is separate: the two units remain dispatched.
        self.assertEqual(0, PackingService.remaining(2, 0, 2, 0))
        self.assertEqual(0, PackingService.remaining(1, 0, 0, 0, needs_shipping=False))

    def test_overpack_and_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            PackingService.assign(3, 0, 0, 2, 2)
        with self.assertRaises(ValueError):
            PackingService.remaining(3, 0, 2, 2)
        with self.assertRaises(ValueError):
            PackingService.assign(1, 0, 0, 0, 1, needs_shipping=False)

    def test_named_box_capacity_and_order_quantity(self):
        self.assertEqual(1, PackingService.assign(3, 0, 0, 0, 2, package_used=0, package_capacity=2))
        with self.assertRaises(ValueError):
            PackingService.assign(3, 0, 0, 2, 1, package_used=2, package_capacity=2)
        with self.assertRaises(ValueError):
            PackingService.assign(3, 0, 0, 2, 2, package_used=0, package_capacity=2)

    def test_weight_requires_matching_units(self):
        self.assertEqual(Decimal('750'), PackingService.package_weight('150', 'g', '300', 'g', 2))
        self.assertEqual(Decimal('150'), PackingService.package_weight('150', 'g', None, None, 0))
        self.assertIsNone(PackingService.package_weight('150', 'g', '0.3', 'kg', 1))
