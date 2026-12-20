"""Opt-in isolated MySQL concurrency test using uniquely named fixture tables."""
import multiprocessing
import os
import queue
import re
import unittest
import uuid
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.billing.GDO_Invoice import GDO_Invoice
from gdo.billing.InvoiceService import InvoiceService
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponUse import GDO_ShopCouponUse
from gdo.shop.ReservationService import ReservationService
from gdo.shop.StockService import StockService
from gdo.shop.CheckoutService import CheckoutService
from gdo.shop.QuoteService import QuoteService
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
from gdo.shop.PackingService import PackingService
from gdo.shop.GDO_ShopReturn import GDO_ShopReturn
from gdo.shop.ReturnService import ReturnService


MODELS = (GDO_Order, GDO_ShopWarehouse, GDO_ShopStock, GDO_ShopReservation,
          GDO_ShopCoupon, GDO_ShopCouponUse, GDO_ShopCart, GDO_ShopCheckout, GDO_ShopOrderItem,
          GDO_ShopProduct, GDO_ShopCartItem, GDO_ShopPackage, GDO_ShopPackageItem, GDO_ShopReturn, GDO_Invoice)


def _refund_in_process(return_id, staff_id, names, barrier, outcomes):
    try:
        Application.init_test(os.getcwd())
        with ExitStack() as patches:
            for model, name in zip(MODELS, names):
                patches.enter_context(patch.object(model, 'gdo_table_name', classmethod(lambda cls, n=name: n)))
                Cache.OCACHE.setdefault(name, {})
            barrier.wait(timeout=10)
            changed = ReturnService.record_external_refund(return_id, staff_id, 'receipt-123',
                                                            datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc))
            outcomes.put('recorded' if changed else 'already_recorded')
    except BaseException as exc:
        outcomes.put(f'error:{type(exc).__name__}:{exc}')
    finally:
        if Application.db().link:
            Application.db().link.close()
            Application.db().link = None


def _cancel_in_process(package_id, names, barrier, outcomes):
    try:
        Application.init_test(os.getcwd())
        with ExitStack() as patches:
            for model, name in zip(MODELS, names):
                patches.enter_context(patch.object(model, 'gdo_table_name', classmethod(lambda cls, n=name: n)))
                Cache.OCACHE.setdefault(name, {})
            barrier.wait(timeout=10)
            changed = PackingService.cancel_empty_package(package_id, datetime.now(timezone.utc))
            outcomes.put('cancelled' if changed else 'already_cancelled')
    except BaseException as exc:
        outcomes.put(f'error:{type(exc).__name__}:{exc}')
    finally:
        if Application.db().link:
            Application.db().link.close()
            Application.db().link = None


def _same_checkout_in_process(warehouse_id, names, barrier, outcomes):
    try:
        Application.init_test(os.getcwd())
        with ExitStack() as patches:
            for model, name in zip(MODELS, names):
                patches.enter_context(patch.object(model, 'gdo_table_name', classmethod(lambda cls, n=name: n)))
                Cache.OCACHE.setdefault(name, {})
            user = MagicMock()
            user.get_id.return_value = '101'
            user.get_lang_iso.return_value = 'en'
            config = MagicMock()
            config.get_config_val.side_effect = {'shop_seller_registration': 'DE-fixture',
                'shop_shipping_amount': '0', 'shop_packaging_amount': '0',
                'shop_shipping_tax_category': 'standard', 'shop_packaging_tax_category': 'standard'}.__getitem__
            patches.enter_context(patch('gdo.shop.CheckoutService.module_shop.instance', return_value=config))
            patches.enter_context(patch.object(InvoiceService, 'issuer',
                                              return_value={'name': 'Fixture seller', 'address': 'Fixture address'}))
            patches.enter_context(patch('gdo.shop.CheckoutService.TaxApi.stored_rules', return_value=[
                {'id': '1', 'rate': '20', 'effective_from': '2026-01-01', 'product_category': 'standard'}]))
            now = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
            details = {'billing_name': 'Fixture buyer', 'billing_address': 'Invoice address',
                       'billing_country': 'DE', 'shipping_country': 'DE', 'customer_type': 'private',
                       'shipping_address': 'Fixture address'}
            cart = GDO_ShopCart.blank({'cart_owner': '101'})
            quote = CheckoutService.calculate(cart, user, details, now)
            fingerprint = QuoteService.fingerprint(quote, warehouse_id)
            barrier.wait(timeout=10)
            result = CheckoutService.accept(user, warehouse_id, details, fingerprint, 'checkout-shared-01', now)
            outcomes.put('order:' + str(result.get_id()))
    except BaseException as exc:
        outcomes.put(f'error:{type(exc).__name__}:{exc}')
    finally:
        if Application.db().link:
            Application.db().link.close()
            Application.db().link = None


def _reserve_in_process(order_id, owner_id, warehouse_id, product_id, coupon_id, names, barrier, outcomes):
    try:
        Application.init_test(os.getcwd())
        models = MODELS
        with ExitStack() as patches:
            for model, name in zip(models, names):
                patches.enter_context(patch.object(model, 'gdo_table_name', classmethod(lambda cls, n=name: n)))
            barrier.wait(timeout=10)
            now = datetime.now(timezone.utc)
            if coupon_id:
                ReservationService.reserve(order_id, owner_id, warehouse_id, {product_id: 1},
                                           now, now + timedelta(minutes=5), coupon_id)
            else:
                StockService.reserve(order_id, owner_id, warehouse_id, {product_id: 1},
                                     now, now + timedelta(minutes=5))
            outcomes.put('reserved')
    except ValueError as exc:
        outcomes.put(f'sold_out:{exc}')
    except BaseException as exc:
        outcomes.put(f'error:{type(exc).__name__}:{exc}')
    finally:
        if Application.db().link:
            Application.db().link.close()
            Application.db().link = None


@unittest.skipUnless(os.environ.get('SHOP_MYSQL_CONCURRENCY_TEST') == '1', 'requires isolated MySQL fixture tables')
class MySQLConcurrencyTest(GDOTestCase):
    def test_two_buyers_cannot_reserve_last_unit(self):
        self._race(coupon=False)

    def test_limited_coupon_and_stock_are_atomic(self):
        self._race(coupon=True)

    def test_simultaneous_same_checkout_key_returns_one_order(self):
        self._race(coupon=False, same_checkout=True)

    def test_simultaneous_parcel_cancellation_returns_one_box(self):
        self._race(coupon=False, cancel_parcel=True)

    def test_simultaneous_manual_refund_record_is_idempotent(self):
        self._race(coupon=False, record_refund=True)

    def _race(self, coupon, same_checkout=False, cancel_parcel=False, record_refund=False):
        Application.init_test(os.getcwd())
        db = Application.db()
        if Application.config('db.name') != 'pygdo_test':
            self.skipTest('requires the isolated pygdo_test schema')
        prefix = 'shoptest_' + uuid.uuid4().hex[:16]
        self.enterContext(patch.object(GDO_ShopProduct, 'translation_table_id', return_value=None))
        models = MODELS
        names = [prefix + '_' + str(i) for i in range(len(models))]
        self.assertTrue(all(re.fullmatch(r'shoptest_[0-9a-f]{16}_(?:[0-9]|1[0-4])', name) for name in names))
        created = []
        workers = []
        try:
            with ExitStack() as patches:
                for model, name in zip(models, names):
                    exists = int(db.query("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() "
                                          f"AND table_name='{name}'").fetchone()[0])
                    if exists:
                        raise RuntimeError('Fixture table name collision')
                    patches.enter_context(patch.object(model, 'gdo_table_name', classmethod(lambda cls, n=name: n)))
                    Cache.OCACHE.setdefault(name, {})
                    db.create_table(model.table())
                    created.append(name)
                warehouse = GDO_ShopWarehouse.blank({'warehouse_name': 'test', 'warehouse_active': '1'}).insert()
                GDO_ShopStock.blank({'stock_warehouse': str(warehouse.get_id()), 'stock_product': '77',
                                     'stock_on_hand': '0' if cancel_parcel else '1'}).insert()
                coupon_id = None
                if coupon:
                    GDO_ShopStock.blank({'stock_warehouse': str(warehouse.get_id()), 'stock_product': '78',
                                         'stock_on_hand': '1'}).insert()
                    coupon_id = int(GDO_ShopCoupon.blank({'coupon_code': 'LAST', 'coupon_enabled': '1',
                                                          'coupon_limit': '1'}).insert().get_id())
                orders = []
                if record_refund:
                    paid = GDO_Order.blank({'order_user': '101', 'order_token': 'return-fixture',
                                            'order_price': '1', 'order_item': '{}', 'order_status': 'paid'}).insert()
                    line = GDO_ShopOrderItem.blank({'order_item_order': str(paid.get_id()), 'order_item_product': '77',
                        'order_item_name': 'Mug', 'order_item_quantity': '1', 'order_item_unit_price': '1',
                        'order_item_discount': '0', 'order_item_tax': '0.20', 'order_item_shipping': '1',
                        'order_item_tax_rule': '{}'}).insert()
                    returned = GDO_ShopReturn.blank({'return_request': 'return-fixture-01', 'return_order': str(paid.get_id()),
                        'return_line': str(line.get_id()), 'return_quantity': '1', 'return_net': '1',
                        'return_tax': '0.20', 'return_state': 'pending'}).insert()
                    orders = [(0, 201), (0, 202)]
                elif cancel_parcel:
                    product = GDO_ShopProduct.blank({'product_id': '77', 'product_slug': 'box',
                        'product_name': 'Box', 'product_price': '1', 'product_packaging': '1'}).insert()
                    paid = GDO_Order.blank({'order_user': '101', 'order_token': 'paid-fixture',
                                            'order_price': '1', 'order_item': '{}', 'order_status': 'paid'}).insert()
                    parcel = GDO_ShopPackage.blank({'package_request': 'parcel-fixture-01', 'package_order': str(paid.get_id()),
                        'package_product': str(product.get_id()), 'package_warehouse': str(warehouse.get_id()),
                        'package_name': 'Box', 'package_status': 'draft'}).insert()
                    orders = [(0, 101), (0, 101)]
                elif same_checkout:
                    GDO_ShopCart.blank({'cart_owner': '101'}).insert()
                    product = GDO_ShopProduct.blank({'product_id': '77', 'product_slug': 'fixture-mug',
                        'product_name': 'Mug', 'product_price': '1.00', 'product_tax_category': 'standard',
                        'product_published': '1', 'product_catalogue': '1', 'product_needs_shipping': '1'}).insert()
                    self.assertEqual('77', str(product.get_id()))
                    GDO_ShopCartItem.blank({'item_owner': '101', 'item_product': '77', 'item_quantity': '1'}).insert()
                    orders = [(0, 101), (0, 101)]
                else:
                    for owner in (101, 102):
                        order = GDO_Order.blank({'order_user': str(owner), 'order_token': f'test-{owner}',
                                                 'order_price': '1', 'order_item': '{}', 'order_status': 'pending'}).insert()
                        orders.append((int(order.get_id()), owner))
                context = multiprocessing.get_context('spawn')
                barrier, outcomes = context.Barrier(2), context.Queue()
                for index, (order_id, owner) in enumerate(orders):
                    product_id = 77 + index if coupon else 77
                    if record_refund:
                        worker = context.Process(target=_refund_in_process,
                                                 args=(int(returned.get_id()), owner, names, barrier, outcomes))
                    elif cancel_parcel:
                        worker = context.Process(target=_cancel_in_process,
                                                 args=(int(parcel.get_id()), names, barrier, outcomes))
                    elif same_checkout:
                        worker = context.Process(target=_same_checkout_in_process,
                                                 args=(int(warehouse.get_id()), names, barrier, outcomes))
                    else:
                        worker = context.Process(target=_reserve_in_process,
                                                 args=(order_id, owner, int(warehouse.get_id()), product_id,
                                                       coupon_id, names, barrier, outcomes))
                    worker.start()
                    workers.append(worker)
                for worker in workers:
                    worker.join(timeout=15)
                    self.assertFalse(worker.is_alive(), 'reservation worker timed out')
                    self.assertEqual(0, worker.exitcode)
                try:
                    results = [outcomes.get(timeout=3), outcomes.get(timeout=3)]
                except queue.Empty:
                    self.fail('reservation worker did not report an outcome')
                if record_refund:
                    self.assertCountEqual(['recorded', 'already_recorded'], results)
                    saved = GDO_ShopReturn.table().select().first().nocache().exec().fetch_object()
                    self.assertEqual('refund_recorded', saved.gdo_val('return_state'))
                    self.assertEqual('receipt-123', saved.gdo_val('return_refund_ref'))
                    self.assertIn(saved.gdo_val('return_recorded_by'), ('201', '202'))
                    self.assertTrue(str(saved.gdo_val('return_recorded_at')).startswith('2026-11-27 18:00:00'))
                elif cancel_parcel:
                    self.assertCountEqual(['cancelled', 'already_cancelled'], results)
                    balance = (GDO_ShopStock.table().select().where(f'stock_warehouse={int(warehouse.get_id())} '
                               'AND stock_product=77').first().nocache().exec().fetch_object())
                    self.assertEqual(1, int(balance.gdo_val('stock_on_hand')))
                    saved = GDO_ShopPackage.table().select().first().nocache().exec().fetch_object()
                    self.assertEqual('cancelled', saved.gdo_val('package_status'))
                elif same_checkout:
                    self.assertTrue(results[0].startswith('order:'), results)
                    self.assertEqual(results[0], results[1])
                    self.assertEqual(1, int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val()))
                    self.assertEqual(1, int(GDO_ShopCheckout.table().select('COUNT(*)').nocache().exec().fetch_val()))
                    self.assertEqual(1, int(GDO_Invoice.table().select('COUNT(*)').nocache().exec().fetch_val()))
                    self.assertEqual(1, int(GDO_ShopOrderItem.table().select('COUNT(*)').nocache().exec().fetch_val()))
                    saved_order = GDO_Order.table().select().first().nocache().exec().fetch_object()
                    self.assertEqual(Decimal('1.20'), Decimal(saved_order.gdo_val('order_price')))
                else:
                    failure = 'Coupon redemption limit reached' if coupon else 'Insufficient available stock'
                    self.assertCountEqual(['reserved', 'sold_out:' + failure], results)
                if cancel_parcel or record_refund:
                    return
                result = GDO_ShopReservation.table().select().nocache().exec()
                rows = []
                while (row := result.fetch_object()) is not None:
                    rows.append(row)
                self.assertEqual(1, len(rows))
                self.assertEqual('1', rows[0].gdo_val('reservation_quantity'))
                if same_checkout:
                    self.assertEqual(results[0].split(':', 1)[1], rows[0].gdo_val('reservation_order'))
                if coupon:
                    uses = GDO_ShopCouponUse.table().select().nocache().exec()
                    use = uses.fetch_object()
                    self.assertIsNotNone(use)
                    self.assertEqual(rows[0].gdo_val('reservation_order'), use.gdo_val('cu_order'))
                    self.assertIsNone(uses.fetch_object())
                    losing_product = 78 if int(rows[0].gdo_val('reservation_product')) == 77 else 77
                    self.assertTrue(StockService.has_available(losing_product, datetime.now(timezone.utc)))
        finally:
            for worker in workers:
                if worker.is_alive():
                    worker.terminate()
                    worker.join(timeout=5)
            # Names are generated above, confirmed absent, and created by this test.
            for name in reversed(created):
                db.query(f'DROP TABLE `{name}`')
                Cache.OCACHE.pop(name, None)
