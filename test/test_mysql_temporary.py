"""Opt-in MySQL check: session-local TEMPORARY tables, no schema wipe."""
import os
import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

from gdotest.TestUtil import GDOTestCase
from gdo.address.GDO_Address import GDO_Address
from gdo.base.Application import Application
from gdo.base.GDO_GDOTable import GDO_GDOTable
from gdo.billing.GDO_Invoice import GDO_Invoice
from gdo.billing.InvoiceService import InvoiceService
from gdo.language.GDO_I18n import GDO_I18n
from gdo.shop.CartService import CartService
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug
from gdo.shop.SlugService import SlugService
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.GDT_WarehouseSelect import GDT_WarehouseSelect
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
from gdo.shop.StockService import StockService
from gdo.payment.GDO_Order import GDO_Order
from gdo.payment.GDO_PaymentJournal import GDO_PaymentJournal
from gdo.payment.module_payment import module_payment
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponUse import GDO_ShopCouponUse
from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.ReservationService import ReservationService
from gdo.shop.GDO_ShopPaymentException import GDO_ShopPaymentException
from gdo.shop.PaymentExceptionService import PaymentExceptionService
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdo.shop.GDO_ShopPackageCapacity import GDO_ShopPackageCapacity
from gdo.shop.PackingService import PackingService
from gdo.shop.method.packing import packing
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.shop.GDO_ShopReturn import GDO_ShopReturn
from gdo.shop.ReturnService import ReturnService
from gdo.shop.CheckoutService import CheckoutService
from gdo.shop.QuoteService import QuoteService
from gdo.shop.method.orders import orders as ShopOrders
from gdo.shop.method.order import order as ShopOrder
from gdo.shop.method.products import products as ShopProducts
from gdo.shop.method.product import product as ShopProduct
from gdo.shop.method.coupon_show import coupon_show
from gdo.shop.method.checkout import checkout
from gdo.tax.GDO_TaxRule import GDO_TaxRule
from gdo.tax.germany import create_domestic_goods_rule
from gdo.tax.method.germany_create import germany_create
from gdo.base.Render import Mode
from gdo.payment_paypal.method.capture import capture as PayPalCapture
from gdo.payment_paypal.PayPalClient import PayPalClient
from unittest.mock import MagicMock


@unittest.skipUnless(os.environ.get('SHOP_MYSQL_TEMP_TEST') == '1', 'requires isolated MySQL test config')
class TemporaryMySQLTest(GDOTestCase):
    def create_temporary_tables(self, db, *classes):
        original = db.query
        with patch.object(db, 'query', side_effect=lambda query, *args, **kwargs:
                          original(query.replace('CREATE TABLE IF NOT EXISTS ',
                                                 'CREATE TEMPORARY TABLE ', 1), *args, **kwargs)):
            for cls in classes:
                table = cls.table()
                db.create_table(table)
                self.addCleanup(original, f'DROP TEMPORARY TABLE IF EXISTS {table.gdo_table_name()}')

    def test_reward_autocomplete(self):
        from gdo.shop.method.coupon_item_set import coupon_item_set
        from gdo.core.method.object_completion import object_completion
        from gdo.core.GDO_User import GDO_User

        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.create_temporary_tables(db, GDO_ShopProduct, GDO_ShopCoupon, GDO_ShopCouponItem)
        self.enterContext(patch.object(GDO_ShopProduct, 'translation_table_id', return_value=None))
        product = GDO_ShopProduct.blank({'product_slug': 'debug', 'product_name': "Giz's <Kit>",
                                         'product_description': 'excluded',
                                         'product_price': '10', 'product_published': '1'}).insert()
        coupon = GDO_ShopCoupon.blank({'coupon_code': 'PRESENT', 'coupon_enabled': '1'}).insert()
        CouponAdminService.set_reward(coupon.get_id(), product.get_id(), 1, '0')
        user = MagicMock()
        user.get_id.return_value = '42'
        self.enterContext(patch.object(GDO_User, 'current', return_value=user))
        reward = coupon_item_set()
        reward._raw_args.pargs = [str(coupon.get_id())]
        fields = reward.parameters()
        self.assertEqual('PRESENT', fields['coupon'].get_value().render_name())
        with patch.object(Application, 'current_href', return_value='/shop.coupon_item_set.1.html'):
            action = reward.get_form().get_href()
        self.assertEqual('/shop.coupon_item_set.html', action.split('?')[0])
        second = GDO_ShopCoupon.blank({'coupon_code': 'SECOND', 'coupon_enabled': '1'}).insert()
        post = coupon_item_set()
        post._raw_args.add_path_vars(action.split('?')[0])
        post._raw_args.resolve_web_path_args(post)
        post.input('coupon', str(second.get_id())).input('product', str(product.get_id()))
        post.input('quantity', '1').input('unit_price', '0')
        with patch.object(CouponAdminService, 'set_reward') as save, patch.object(post, 'reply'):
            post.form_submitted()
            save.assert_called_once_with(second.get_id(), product.get_id(), 1, '0')
        loader = self.enterContext(patch('gdo.core.method.object_completion.ModuleLoader.instance'))
        module = loader.return_value.get_module.return_value
        module.get_method_klasses.return_value = {'coupon_item_set': coupon_item_set}
        module.gdo_method_connectors.return_value = 'web'
        server = MagicMock()
        server.get_connector.return_value.get_name.return_value = 'web'
        user.is_system.return_value = False
        user.is_authenticated.return_value = True
        permission = self.enterContext(patch('gdo.core.GDO_Permission.GDO_Permission.has_permission', return_value=True))
        self.enterContext(patch.object(coupon_item_set, '_disabled_in_server', return_value=False))
        for scope, term, row in [('product', 'present', product), ('product', 'debug', product),
                                 ('coupon', 'debug', coupon), ('coupon', 'present', coupon),
                                 ('coupon', 'excluded', None), ('product', 'excluded', None)]:
            method = object_completion().env_user(user).env_server(server)
            for name, value in fields[scope].gdo_completion_data().items():
                method.input(name, value)
            method.input('q', term)
            expected = [reward.object_lookups[scope].item(row)] if row else []
            self.assertEqual(expected, method.gdo_execute().render_json())
        permission.return_value = False
        method.input('q', 'debug')
        self.assertEqual([], method.gdo_completion_items())
        fields['product'].val(str(product.get_id()))
        markup = fields['product'].render_form()
        self.assertIn('/core.object_completion.json', markup)
        self.assertNotIn("Giz's <Kit>", markup)
        self.assertIn('debug', markup)

    def test_terminal_unpaid_checkout_releases_stock_and_coupon_before_expiry(self):
        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.create_temporary_tables(db, GDO_Order, GDO_PaymentJournal, GDO_ShopPaymentException,
                                     GDO_ShopReservation, GDO_ShopCouponUse, GDO_ShopCoupon,
                                     GDO_ShopWarehouse, GDO_ShopProduct, GDO_ShopStock)
        self.enterContext(patch.object(GDO_ShopProduct, 'translation_table_id', return_value=None))
        now = datetime.now(timezone.utc)
        expires = now + timedelta(minutes=10)
        warehouse = GDO_ShopWarehouse.blank({'warehouse_name': 'Test'}).insert()
        product = GDO_ShopProduct.blank({'product_slug': 'test', 'product_name': 'Test',
                                         'product_price': '10', 'product_published': '1',
                                         'product_needs_shipping': '1'}).insert()
        coupon = GDO_ShopCoupon.blank({'coupon_code': 'SINGLE', 'coupon_enabled': '1',
                                      'coupon_limit': '1'}).insert()
        StockService.set_on_hand(warehouse.get_id(), product.get_id(), 1, now)
        order = GDO_Order.blank({'order_user': '12345', 'order_token': 'stripe-expired',
                                 'order_price': '10', 'order_item': '{}',
                                 'order_processor': 'payment_stripe'}).insert()
        other = GDO_Order.blank({'order_user': '12345', 'order_token': 'fresh-order',
                                 'order_price': '10', 'order_item': '{}'}).insert()
        items = {int(product.get_id()): 1}
        self.assertTrue(ReservationService.reserve(order.get_id(), 12345, warehouse.get_id(), items,
                                                   now, expires, coupon.get_id()))
        self.assertFalse(StockService.has_available(product.get_id(), now))
        with patch.object(GDO_Order, 'get_item', return_value=GDO_ShopPurchase.blank()), \
                patch.object(GDO_Order, 'gdo_value', return_value=MagicMock()):
            self.assertTrue(order.release_payment_hold('payment_stripe'))
            self.assertEqual('cancelled', order.gdo_val('order_status'))
            self.assertFalse(order.release_payment_hold('payment_stripe'))
            self.assertTrue(StockService.has_available(product.get_id(), now))
            self.assertTrue(ReservationService.reserve(other.get_id(), 12345, warehouse.get_id(), items,
                                                       now, expires, coupon.get_id()))
            self.assertFalse(asyncio.run(order.complete('ch_late')))
        self.assertEqual('needs_review', order.gdo_val('order_status'))
        self.assertFalse(StockService.has_available(product.get_id(), now))

    def test_product_translation_round_trip(self):
        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.create_temporary_tables(db, GDO_ShopProduct, GDO_GDOTable, GDO_I18n)
        GDO_GDOTable.blank({'gdot_module': '21', 'gdot_name': 'GDO_ShopProduct'}).insert()
        with patch.object(GDO_ShopProduct, 'gdo_module') as module:
            module.return_value.get_id.return_value = '21'
            item = GDO_ShopProduct.blank({
                'product_slug': 'i18n-test', 'product_name': 'Source', 'product_price': '1.00',
                'product_long_description': 'Source details',
            }).insert()
            item.set_translation('product_name', 'de', 'Größe "und" Maß')
            item.set_translation('product_name', 'de', 'Do not replace', overwrite=False)
            item.set_translation('product_long_description', 'de', 'Zusatzmodule kosten extra.')
            by_object = GDO_ShopProduct.translations_for([item], 'DE')
            self.assertEqual({'product_name': 'Größe "und" Maß',
                              'product_long_description': 'Zusatzmodule kosten extra.'},
                             by_object[item.translation_object_key()])
            self.assertEqual('Source', item.translated('product_name', 'fr'))
            self.assertEqual('Größe "und" Maß', item.column('product_name').translated('de'))
            with patch.object(GDO_I18n, 'replace', side_effect=AssertionError('Must update in place')):
                item.set_translation('product_name', 'de', 'Aktualisierter Titel')
            self.assertEqual('Aktualisierter Titel', item.translated('product_name', 'de'))
            item.set_translation('product_name', 'de', None)
            self.assertEqual('Source', item.translated('product_name', 'de'))
            item.delete()
            self.assertEqual('0', str(GDO_I18n.table().select('COUNT(*)').exec().fetch_val()))

    def test_free_digital_gift(self):
        from gdo.gdo_website.ElevenDBGAfterPayment import ElevenDBGAfterPayment
        from gdo.gdo_website.GDO_ElevenDBGLicense import GDO_ElevenDBGLicense

        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.create_temporary_tables(
            db, GDO_ShopProduct, GDO_ShopCart, GDO_ShopCartItem, GDO_Order, GDO_ShopReservation,
            GDO_ShopCoupon, GDO_ShopCouponUse, GDO_ShopCouponEffect, GDO_ShopCouponItem,
            GDO_ShopOrderItem, GDO_ShopCheckout, GDO_Invoice, GDO_ElevenDBGLicense)
        self.enterContext(patch.object(GDO_ShopProduct, 'translation_table_id', return_value=None))
        config = self.enterContext(patch('gdo.shop.CheckoutService.module_shop.instance')).return_value
        config.get_config_val.return_value = 'DE123'
        config.sandbox_product_id.return_value = 0
        self.enterContext(patch.object(InvoiceService, 'issuer', return_value={'name': 'Shop', 'address': 'Test'}))
        self.enterContext(patch('gdo.shop.CheckoutService.TaxApi.stored_rules', return_value=[
            {'id': '1', 'rate': '19', 'effective_from': '2026-01-01', 'product_category': 'standard'}]))
        provider = MagicMock()
        provider.gdo_shop_after_payment_actions.return_value = {'elevendbg_license': ElevenDBGAfterPayment}
        self.enterContext(patch('gdo.shop.GDT_AfterPayment.ModuleLoader.instance')).return_value.enabled.return_value = [provider]
        self.enterContext(patch.object(module_payment, 'instance', return_value=None))
        product = GDO_ShopProduct.blank({'product_slug': '11dbg', 'product_name': '11dbg',
            'product_price': '119', 'product_published': '1', 'product_needs_shipping': '0',
            'product_tax_category': 'standard', 'prod_after_paid': '{"action":"elevendbg_license"}'}).insert()
        coupon = GDO_ShopCoupon.blank({'coupon_code': 'GIFT', 'coupon_enabled': '1', 'coupon_limit': '1'}).insert()
        CouponAdminService.set_reward(coupon.get_id(), product.get_id(), 1, '0')
        user = MagicMock()
        user.get_id.return_value = '12345'
        user.get_lang_iso.return_value = 'en'
        details = {'billing_name': 'Buyer', 'billing_address': 'Test address', 'billing_country': 'DE',
                   'customer_type': 'private', 'coupon': 'GIFT'}
        now = datetime.now(timezone.utc)
        cart = GDO_ShopCart.blank({'cart_owner': '12345'})
        quote = CheckoutService.calculate(cart, user, details, now)
        self.assertEqual('0.00', quote['total'])
        args = (user, None, details, QuoteService.fingerprint(quote, None), 'gift-checkout-001', now)
        with patch.object(ElevenDBGAfterPayment, 'execute_paid', side_effect=ValueError('licence failed')):
            with self.assertRaisesRegex(ValueError, 'licence failed'):
                CheckoutService.accept(*args)
        for cls in (GDO_Order, GDO_Invoice, GDO_ShopCouponUse, GDO_ShopCheckout, GDO_ElevenDBGLicense):
            self.assertIsNone(cls.table().select().first().nocache().exec().fetch_object())
        order = CheckoutService.accept(*args)
        self.assertEqual('paid', order.gdo_val('order_status'))
        self.assertIsNone(order.gdo_val('order_capture_id'))
        self.assertEqual('consumed', GDO_ShopCouponUse.table().get_by_id(order.get_id()).gdo_val('cu_state'))
        self.assertEqual(order.get_id(), CheckoutService.accept(*args).get_id())
        user.get_id.return_value = '54321'
        with self.assertRaisesRegex(ValueError, 'redemption limit'):
            CheckoutService.accept(*args)
        licenses = list(GDO_ElevenDBGLicense.owned(12345).exec())
        self.assertEqual([str(order.get_id())], [row.gdo_val('edbg_order') for row in licenses])

    def test_credit_coupon(self):
        from gdo.core.GDO_UserSetting import GDO_UserSetting
        from gdo.core.GDT_UserSetting import GDT_UserSetting
        from gdo.payment_credits.GDT_Credits import GDT_Credits
        from gdo.payment_credits.GDO_CreditsCoupon import GDO_CreditsCoupon
        from gdo.payment_credits.GDO_CreditsGift import GDO_CreditsGift
        from gdo.shop.method.coupon_create import coupon_create
        from gdo.shop.method.coupon_redeem import coupon_redeem

        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.enterContext(patch.dict(GDT_UserSetting.KNOWN, credits=GDT_Credits('credits')))
        self.create_temporary_tables(db, GDO_CreditsCoupon, GDO_CreditsGift, GDO_UserSetting)

        def run(method, uid, reward='1000credits'):
            method._env_user = MagicMock()
            method._env_user.get_id.return_value = str(uid)
            method.has_permission = MagicMock(return_value=True)
            method._raw_args.add_cli_line(['DEMO', reward, '--limit=2'] if isinstance(method, coupon_create) else ['DEMO'])
            method.reply = lambda key, args: args
            method.err = lambda key: False
            with patch(f'{method.__module__}.module_enabled', return_value=True):
                return method.gdo_execute()

        self.assertFalse(run(coupon_create(), 1, '0credits'))
        self.assertTrue(run(coupon_create(), 1))
        self.assertFalse(run(coupon_create(), 1))
        with patch.object(GDO_CreditsCoupon, 'increase', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                run(coupon_redeem(), 2)
        self.assertEqual((1000,), run(coupon_redeem(), 2))
        self.assertFalse(run(coupon_redeem(), 2))
        self.assertEqual((1000,), run(coupon_redeem(), 3))
        self.assertFalse(run(coupon_redeem(), 4))
        self.assertEqual('1000', GDO_UserSetting.table().get_by_id('2', 'credits').gdo_val('uset_val'))

    def test_cart_round_trip(self):
        Application.init_test(os.getcwd())
        db = Application.db()
        if not db or Application.config('db.name') != 'pygdo_test':
            self.skipTest('isolated pygdo_test database unavailable')
        self.create_temporary_tables(
            db, GDO_ShopProduct, GDO_ShopCart, GDO_ShopCartItem, GDO_ShopSlug, GDO_Order, GDO_ShopWarehouse,
            GDO_PaymentJournal, GDO_ShopStock, GDO_ShopReservation, GDO_ShopCoupon, GDO_ShopCouponUse, GDO_ShopCouponEffect,
            GDO_ShopCouponItem, GDO_ShopPaymentException, GDO_ShopPackageCapacity, GDO_ShopOrderItem,
            GDO_ShopPackage, GDO_ShopPackageItem, GDO_ShopCheckout, GDO_ShopReturn, GDO_TaxRule, GDO_Invoice, GDO_Address,
        )
        self.enterContext(patch.object(GDO_ShopProduct, 'translation_table_id', return_value=None))
        staff = MagicMock()
        staff.is_authenticated.return_value = True
        staff.get_id.return_value = '101'
        staff.get_effective_user.return_value = staff
        form_method = germany_create()
        form_method._env_user = staff
        form_method.reply = MagicMock()
        form_method.err = MagicMock()
        for key, value in {'seller_registration': 'DE123', 'effective_from': '2026-01-01',
                           'category': 'standard', 'reviewed': '1', 'csrf': 'valid', 'submit': '1'}.items():
            form_method.input(key, value)
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application, 'current_href', return_value='/tax.germany_create.html'), \
                patch.object(Application, 'is_unit_test', return_value=False), \
                patch.object(Application, 'is_html', return_value=True), \
                patch.object(Application, 'status'), \
                patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=staff), \
                patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']), \
                patch('gdo.form.GDT_CSRF.Cache.set'):
            form_method.gdo_execute()
        form_method.err.assert_not_called()
        form_method.reply.assert_called_once()
        standard = GDO_TaxRule.table().select().where("tax_product_category='standard'").first().nocache().exec().fetch_object()
        reduced = create_domestic_goods_rule('DE123', '2026-01-01', 'reduced')
        self.assertEqual(Decimal('19'), Decimal(standard.gdo_val('tax_rate')))
        self.assertEqual(Decimal('7'), Decimal(reduced.gdo_val('tax_rate')))
        with self.assertRaises(ValueError):
            create_domestic_goods_rule('DE123', '2026-01-01', 'standard')
        self.assertEqual(2, int(GDO_TaxRule.table().select('COUNT(*)').nocache().exec().fetch_val()))
        # Exercise the real HTML template, not only the form's Python fields.
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application.STORAGE, 'environ', {'REQUEST_URI': '/shop.checkout.html'}, create=True), \
                patch('gdo.shop.GDT_WarehouseSelect.GDT_WarehouseSelect.gdo_choices',
                      return_value={'3': 'Test warehouse'}):
            checkout_html = checkout().env_user(staff).get_form().render(Mode.render_html)
        self.assertIn('Test warehouse', checkout_html)
        self.assertIn('name="csrf"', checkout_html)
        self.assertIn('name="preview"', checkout_html)
        self.assertIn('name="accept"', checkout_html)
        product = SlugService.create({'product_slug': 'mug', 'product_name': 'Mug',
                                      'product_price': '10.0000', 'product_published': '1',
                                      'product_catalogue': '1', 'product_packaging': '0',
                                      'product_needs_shipping': '1', 'product_tax_category': 'standard',
                                      'product_weight': '300', 'product_weight_unit': 'g'})
        SlugService.create({'product_slug': 'hidden-mug', 'product_name': 'Hidden Mug',
                            'product_price': '1', 'product_published': '0', 'product_catalogue': '1',
                            'product_packaging': '0', 'product_needs_shipping': '1'})
        catalogue = ShopProducts()
        catalogue.param_val = MagicMock(return_value='mug')
        catalogue.t = MagicMock(side_effect=lambda key, args: args[0] if key == 'shop_product_row' else 'empty')
        catalogue.reply = MagicMock()
        with patch.object(Application, 'IS_HTTP', False):
            catalogue.gdo_execute()
        catalogue.reply.assert_called_once_with('%s', ('mug',))
        catalogue.param_val.return_value = "mug' OR 1=1 -- "
        catalogue.reply.reset_mock()
        with patch.object(Application, 'IS_HTTP', False):
            catalogue.gdo_execute()
        catalogue.reply.assert_called_once_with('%s', ('empty',))
        box = SlugService.create({'product_slug': 'box', 'product_name': 'Box', 'product_price': '1',
                                  'product_cost': '0.35',
                                  'product_published': '0', 'product_catalogue': '0', 'product_packaging': '1',
                                  'product_needs_shipping': '0', 'product_weight': '150', 'product_weight_unit': 'g'})
        PackingService.set_capacity(box.get_id(), product.get_id(), 2)
        capacity = (GDO_ShopPackageCapacity.table().select()
                    .where(f'pc_package={int(box.get_id())} AND pc_product={int(product.get_id())}')
                    .first().nocache().exec().fetch_object())
        self.assertEqual(2, int(capacity.gdo_val('pc_quantity')))
        CartService.change(12345, 'mug', 2)
        CartService.change(12345, 'mug', 1)
        where = f'item_owner=12345 AND item_product={int(product.get_id())}'
        row = GDO_ShopCartItem.table().select().where(where).first().nocache().exec().fetch_object()
        self.assertEqual(3, int(row.gdo_val('item_quantity')))
        CartService.change(12345, 'mug', -1)
        row = GDO_ShopCartItem.table().select().where(where).first().nocache().exec().fetch_object()
        self.assertEqual(2, int(row.gdo_val('item_quantity')))
        CartService.change(12345, 'mug', -2)
        row = GDO_ShopCartItem.table().select().where(where).first().nocache().exec().fetch_object()
        self.assertIsNotNone(row)
        self.assertEqual(0, int(row.gdo_val('item_quantity')))
        zero_user = MagicMock()
        zero_user.get_id.return_value = '12345'
        self.assertEqual([], GDO_ShopCart.blank({'cart_owner': '12345'}).gdo_order_items(zero_user))
        with self.assertRaises(ValueError):
            CartService.change(12345, 'mug', -1)
        CartService.change(12345, 'mug', 3)
        user = MagicMock()
        user.get_id.return_value = '12345'
        cart = GDO_ShopCart.blank({'cart_owner': '12345'})
        self.assertFalse(cart.gdo_can_purchase(user))
        self.assertEqual('physical', cart.gdo_order_items(user)[0]['product_type'])
        self.assertEqual(3, cart.gdo_order_items(user)[0]['quantity'])
        db.begin()
        self.assertEqual(3, cart.gdo_order_items(user, lock=True)[0]['quantity'])
        db.commit()
        user.get_id.return_value = '54321'
        with self.assertRaises(ValueError):
            cart.gdo_order_items(user)
        self.assertIsNone(GDO_ShopCartItem.table().select().where('item_owner=54321').first().nocache().exec().fetch_object())
        CartService.change(12345, 'mug')
        self.assertIsNone(GDO_ShopCartItem.table().select().where(where).first().nocache().exec().fetch_object())
        alias = GDO_ShopSlug.table().select().where("slug_name='mug'").first().nocache().exec().fetch_object()
        self.assertEqual(int(product.get_id()), int(alias.gdo_val('slug_product')))
        current = GDO_ShopProduct.table().select().where(f'product_id={int(product.get_id())}').first().nocache().exec().fetch_object()
        self.assertEqual('mug', current.gdo_val('product_slug'))
        warehouse = GDO_ShopWarehouse.blank({'warehouse_name': 'A', 'warehouse_active': '1'}).insert()
        default_warehouse = GDO_ShopWarehouse.blank({'warehouse_name': 'Default'}).insert()
        persisted_default = (GDO_ShopWarehouse.table().select()
                             .where(f'warehouse_id={int(default_warehouse.get_id())}')
                             .first().nocache().exec().fetch_object())
        self.assertEqual('1', persisted_default.gdo_val('warehouse_active'))
        inactive = GDO_ShopWarehouse.blank({'warehouse_name': 'Inactive', 'warehouse_active': '0'}).insert()
        unsafe_name = GDO_ShopWarehouse.blank({'warehouse_name': '<script>bad</script>', 'warehouse_active': '1'}).insert()
        choices = GDT_WarehouseSelect('warehouse').gdo_choices()
        self.assertEqual('A', choices[str(warehouse.get_id())])
        self.assertNotIn(str(inactive.get_id()), choices)
        self.assertEqual('&lt;script&gt;bad&lt;/script&gt;', choices[str(unsafe_name.get_id())])
        GDO_ShopStock.blank({'stock_warehouse': str(warehouse.get_id()), 'stock_product': str(product.get_id()), 'stock_on_hand': '1'}).insert()
        def order(token):
            return GDO_Order.blank({'order_user': '12345', 'order_token': token,
                                    'order_price': '10', 'order_item': '{}', 'order_status': 'pending'}).insert()
        first, second = order('order-a'), order('order-b')
        now = datetime(2026, 11, 27, tzinfo=timezone.utc)
        expiry = now + timedelta(minutes=5)
        self.assertTrue(StockService.has_available(product.get_id(), now))
        warehouse.save_val('warehouse_active', '0')
        self.assertFalse(StockService.has_available(product.get_id(), now))
        warehouse.save_val('warehouse_active', '1')
        items = {int(product.get_id()): 1}
        self.assertTrue(StockService.reserve(first.get_id(), 12345, warehouse.get_id(), items, now, expiry))
        self.assertFalse(StockService.has_available(product.get_id(), now))
        self.assertTrue(StockService.has_available(product.get_id(), expiry))
        self.assertFalse(StockService.reserve(first.get_id(), 12345, warehouse.get_id(), items, now, expiry))
        with self.assertRaises(ValueError):
            StockService.set_on_hand(warehouse.get_id(), product.get_id(), 0, now)
        warehouse_b = GDO_ShopWarehouse.blank({'warehouse_name': 'B', 'warehouse_active': '1'}).insert()
        StockService.set_on_hand(warehouse_b.get_id(), product.get_id(), 2, now)
        third_warehouse_order = order('warehouse-b')
        self.assertTrue(StockService.reserve(third_warehouse_order.get_id(), 12345, warehouse_b.get_id(), items, now, expiry))
        with self.assertRaises(ValueError):
            StockService.reserve(second.get_id(), 12345, warehouse.get_id(), items, now, expiry)
        later = expiry + timedelta(seconds=1)
        self.assertTrue(StockService.reserve(second.get_id(), 12345, warehouse.get_id(), items, later, later + timedelta(minutes=5)))
        self.assertEqual('expired', ReservationService.consume(first.get_id(), 12345, warehouse.get_id(), items, later))
        purchase = GDO_ShopPurchase.blank({'purchase_owner': '12345', 'purchase_warehouse': str(warehouse.get_id()),
                                           'purchase_quote': json.dumps({'total': '10.00', 'lines': [
                                               {'product_id': int(product.get_id()), 'product_type': 'physical', 'quantity': 1}]})})
        payer = MagicMock()
        payer.get_id.return_value = '12345'
        payer.get_effective_user.return_value = payer
        with patch.object(GDO_Order, 'get_item', return_value=purchase), \
                patch.object(GDO_Order, 'gdo_value', return_value=payer), \
                patch('gdo.shop.GDO_ShopPurchase.datetime') as clock:
            clock.now.return_value = later
            self.assertFalse(asyncio.run(first.complete('capture-a', processor='test')))
        self.assertFalse(PaymentExceptionService.record_late_capture(first.get_id(), 'test', 'capture-a'))
        self.assertTrue(PaymentExceptionService.record_late_capture(first.get_id(), 'test', 'capture-b'))
        self.assertFalse(asyncio.run(first.complete('capture-a')))
        self.assertEqual('needs_review', first.gdo_val('order_status'))
        with self.assertRaises(ValueError):
            StockService.reserve(first.get_id(), 12345, warehouse.get_id(), items, later, later + timedelta(minutes=5))
        other = SlugService.create({'product_slug': 'plate', 'product_name': 'Plate',
                                    'product_price': '4', 'product_published': '1',
                                    'product_catalogue': '1', 'product_packaging': '0',
                                    'product_needs_shipping': '1', 'product_tax_category': 'standard'})
        GDO_ShopStock.blank({'stock_warehouse': str(warehouse.get_id()), 'stock_product': str(other.get_id()), 'stock_on_hand': '1'}).insert()
        coupon = GDO_ShopCoupon.blank({'coupon_code': 'ONE', 'coupon_enabled': '1', 'coupon_limit': '1'}).insert()
        third, fourth = order('order-c'), order('order-d')
        # Let the expired original hold be reclaimed by this scenario.
        hold_until = later + timedelta(minutes=5)
        third_items = {int(product.get_id()): 1}
        fourth_items = {int(other.get_id()): 1}
        # The second order still holds the mug, so use the time after its expiry.
        after = hold_until + timedelta(seconds=1)
        until = after + timedelta(minutes=5)
        self.assertTrue(ReservationService.reserve(third.get_id(), 12345, warehouse.get_id(), third_items, after, until, coupon.get_id()))
        self.assertFalse(ReservationService.reserve(third.get_id(), 12345, warehouse.get_id(), third_items, after, until, coupon.get_id()))
        with self.assertRaises(ValueError):
            ReservationService.reserve(fourth.get_id(), 12345, warehouse.get_id(), fourth_items, after, until, coupon.get_id())
        rejected = GDO_ShopReservation.table().select().where(f'reservation_order={int(fourth.get_id())}').first().nocache().exec().fetch_object()
        self.assertIsNone(rejected, 'a coupon failure must roll back the stock hold')
        db.begin()
        with self.assertRaises(ValueError):
            ReservationService.reserve(fourth.get_id(), 12345, warehouse.get_id(), fourth_items, after, until, coupon.get_id())
        db.rollback()
        rejected = GDO_ShopReservation.table().select().where(f'reservation_order={int(fourth.get_id())}').first().nocache().exec().fetch_object()
        self.assertIsNone(rejected, 'outer checkout transaction must roll back both holds')
        after_expiry = until + timedelta(seconds=1)
        self.assertTrue(ReservationService.reserve(fourth.get_id(), 12345, warehouse.get_id(), fourth_items,
                                                   after_expiry, after_expiry + timedelta(minutes=5), coupon.get_id()))
        paid_purchase = GDO_ShopPurchase.blank({'purchase_owner': '12345', 'purchase_warehouse': str(warehouse.get_id()),
                                                'purchase_coupon': str(coupon.get_id()),
                                                'purchase_quote': json.dumps({'total': '4.00', 'lines': [
                                                    {'product_id': int(other.get_id()), 'product_type': 'physical', 'quantity': 1}]})})
        with patch.object(GDO_Order, 'get_item', return_value=paid_purchase), \
                patch.object(GDO_Order, 'gdo_value', return_value=payer), \
                patch('gdo.shop.GDO_ShopPurchase.datetime') as clock:
            clock.now.return_value = after_expiry
            self.assertTrue(asyncio.run(fourth.complete('capture-d', processor='test')))
            self.assertFalse(asyncio.run(fourth.complete('capture-d', processor='test')))
        self.assertEqual('paid', fourth.gdo_val('order_status'))
        missing_order = order('missing-hold')
        missing_purchase = GDO_ShopPurchase.blank({'purchase_owner': '12345', 'purchase_warehouse': str(warehouse.get_id()),
                                                    'purchase_quote': json.dumps({'total': '10.00', 'lines': [
                                                        {'product_id': int(product.get_id()), 'product_type': 'physical', 'quantity': 1}]})})
        with patch.object(GDO_Order, 'get_item', return_value=missing_purchase), \
                patch.object(GDO_Order, 'gdo_value', return_value=payer):
            self.assertFalse(asyncio.run(missing_order.complete('missing-capture', processor='test')))
        self.assertEqual('needs_review', missing_order.gdo_val('order_status'))
        exception = (GDO_ShopPaymentException.table().select().where("spe_processor='test' AND spe_capture='missing-capture'")
                     .first().nocache().exec().fetch_object())
        self.assertEqual('reservation_mismatch', exception.gdo_val('spe_reason'))
        partial_order = order('partial-hold')
        def partial_then_fail(*_args):
            partial_stock = (GDO_ShopStock.table().select().where(f'stock_warehouse={int(warehouse.get_id())} '
                             f'AND stock_product={int(product.get_id())}').first().nocache().exec().fetch_object())
            partial_stock.save_val('stock_on_hand', '0')
            raise ValueError('simulated late validation failure')
        with patch.object(GDO_Order, 'get_item', return_value=missing_purchase), \
                patch.object(GDO_Order, 'gdo_value', return_value=payer), \
                patch('gdo.shop.GDO_ShopPurchase.ReservationService.consume', side_effect=partial_then_fail):
            self.assertFalse(asyncio.run(partial_order.complete('partial-capture', processor='test')))
        restored_stock = (GDO_ShopStock.table().select().where(f'stock_warehouse={int(warehouse.get_id())} '
                          f'AND stock_product={int(product.get_id())}').first().nocache().exec().fetch_object())
        self.assertEqual(1, int(restored_stock.gdo_val('stock_on_hand')))
        self.assertEqual('needs_review', partial_order.gdo_val('order_status'))
        self.assertEqual('already_consumed', ReservationService.consume(fourth.get_id(), 12345, warehouse.get_id(),
                                                                        fourth_items, after_expiry, coupon.get_id()))
        stock = (GDO_ShopStock.table().select().where(f'stock_warehouse={int(warehouse.get_id())} '
                 f'AND stock_product={int(other.get_id())}').first().nocache().exec().fetch_object())
        self.assertEqual(0, int(stock.gdo_val('stock_on_hand')))
        use = (GDO_ShopCouponUse.table().select().where(f'cu_order={int(fourth.get_id())}')
               .first().nocache().exec().fetch_object())
        self.assertEqual('consumed', use.gdo_val('cu_state'))
        pack_order = order('order-pack')
        pack_order.save_val('order_status', 'paid')
        line = GDO_ShopOrderItem.blank({'order_item_order': str(pack_order.get_id()),
                                       'order_item_product': str(product.get_id()), 'order_item_name': 'Mug',
                                       'order_item_quantity': '3', 'order_item_cancelled': '0',
                                       'order_item_unit_price': '10', 'order_item_discount': '0',
                                       'order_item_tax': '6', 'order_item_shipping': '1',
                                       'order_item_weight': '300', 'order_item_weight_unit': 'g',
                                       'order_item_tax_rule': '{}'}).insert()
        StockService.set_on_hand(warehouse.get_id(), box.get_id(), 2, datetime.now(timezone.utc))
        with patch.object(GDO_Order, 'get_item', return_value=paid_purchase):
            options = PackingService.package_options(pack_order, datetime.now(timezone.utc))
            self.assertEqual('Box (available: 2)', options[str(box.get_id())])
            self.assertNotIn(str(product.get_id()), options)
            parcel_a = PackingService.create_package(pack_order.get_id(), box.get_id(), 'package-request-a', datetime.now(timezone.utc))
            duplicate = PackingService.create_package(pack_order.get_id(), box.get_id(), 'package-request-a', datetime.now(timezone.utc))
            self.assertEqual(parcel_a.get_id(), duplicate.get_id())
            parcel_b = PackingService.create_package(pack_order.get_id(), box.get_id(), 'package-request-b', datetime.now(timezone.utc))
            self.assertEqual('Box (available: 0)', PackingService.package_options(pack_order, datetime.now(timezone.utc))[str(box.get_id())])
            with patch.object(GDO_ShopPackage, 'save_val', side_effect=RuntimeError('simulated parcel write failure')):
                with self.assertRaises(RuntimeError):
                    PackingService.cancel_empty_package(parcel_b.get_id(), datetime.now(timezone.utc))
            self.assertEqual('Box (available: 0)', PackingService.package_options(pack_order, datetime.now(timezone.utc))[str(box.get_id())])
            unchanged = (GDO_ShopPackage.table().select().where(f'package_id={int(parcel_b.get_id())}')
                         .first().nocache().exec().fetch_object())
            self.assertEqual('draft', unchanged.gdo_val('package_status'))
            self.assertTrue(PackingService.cancel_empty_package(parcel_b.get_id(), datetime.now(timezone.utc)))
            self.assertFalse(PackingService.cancel_empty_package(parcel_b.get_id(), datetime.now(timezone.utc)))
            self.assertEqual('Box (available: 1)', PackingService.package_options(pack_order, datetime.now(timezone.utc))[str(box.get_id())])
            self.assertIn('cancelled, weight 150.000 g, box returned; recorded cost 0.3500 EUR',
                          packing.summary(pack_order.get_id()))
            parcel_b = PackingService.create_package(pack_order.get_id(), box.get_id(), 'package-request-c', datetime.now(timezone.utc))
            box.save_val('product_cost', '0.90')
            saved_parcel = (GDO_ShopPackage.table().select().where(f'package_id={int(parcel_b.get_id())}')
                            .first().nocache().exec().fetch_object())
            self.assertEqual('0.3500', saved_parcel.gdo_val('package_cost'))
        box_stock = (GDO_ShopStock.table().select().where(f'stock_warehouse={int(warehouse.get_id())} '
                     f'AND stock_product={int(box.get_id())}').first().nocache().exec().fetch_object())
        self.assertEqual(0, int(box_stock.gdo_val('stock_on_hand')))
        self.assertEqual(1, PackingService.assign_order_line(parcel_a.get_id(), line.get_id(), 2))
        with self.assertRaises(ValueError):
            PackingService.cancel_empty_package(parcel_a.get_id(), datetime.now(timezone.utc))
        with self.assertRaises(ValueError):
            PackingService.assign_order_line(parcel_a.get_id(), line.get_id(), 1)
        StockService.set_on_hand(warehouse.get_id(), product.get_id(), 2, after_expiry + timedelta(hours=1))
        CartService.change(12345, 'mug', 2)
        payer.get_lang_iso.return_value = 'en'
        details = {'billing_name': 'Test Buyer', 'billing_address': 'Invoice address',
                   'billing_country': 'DE', 'shipping_country': 'DE', 'customer_type': 'private',
                   'shipping_name': 'Test Recipient', 'shipping_address': 'Test address'}
        billing_card = GDO_Address.blank({'address_owner': '12345', 'address_name': 'Test Buyer',
                                          'address_text': 'Invoice address', 'address_country': 'DE'}).insert()
        shipping_card = GDO_Address.blank({'address_owner': '12345', 'address_name': 'Test Recipient',
                                           'address_text': 'Test address', 'address_country': 'DE'}).insert()
        config_values = {'shop_seller_registration': 'DE123', 'shop_shipping_amount': '4',
                         'shop_packaging_amount': '1', 'shop_shipping_tax_category': 'standard',
                         'shop_packaging_tax_category': 'standard'}
        config = MagicMock()
        config.get_config_val.side_effect = lambda key: config_values[key]
        fictional_rules = [{'id': '1', 'rate': '20', 'effective_from': '2026-01-01',
                            'product_category': 'standard'}]
        checkout_now = after_expiry + timedelta(hours=1)
        with patch('gdo.shop.CheckoutService.module_shop.instance', return_value=config), \
                patch.object(InvoiceService, 'issuer', return_value={'name': 'Test Seller', 'address': 'Seller address'}), \
                patch('gdo.shop.CheckoutService.TaxApi.stored_rules', return_value=fictional_rules):
            cart = GDO_ShopCart.blank({'cart_owner': '12345'})
            preview = CheckoutService.calculate(cart, payer, details, checkout_now)
            fingerprint = QuoteService.fingerprint(preview, warehouse.get_id())
            before_customer_change = int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val())
            with self.assertRaises(ValueError):
                CheckoutService.accept(payer, warehouse.get_id(), details | {'customer_type': 'company'},
                                       fingerprint, 'checkout-type-test', checkout_now)
            self.assertEqual(before_customer_change, int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val()))
            current_product = (GDO_ShopProduct.table().select().where(f'product_id={int(product.get_id())}')
                               .first().nocache().exec().fetch_object())
            current_product.save_val('product_price', '11')
            with self.assertRaises(ValueError):
                CheckoutService.accept(payer, warehouse.get_id(), details, fingerprint,
                                       'checkout-stale-01', checkout_now)
            current_product.save_val('product_price', '10')
            before_holds = int(GDO_ShopReservation.table().select('COUNT(*)').nocache().exec().fetch_val())
            with patch.object(InvoiceService, 'issue', side_effect=ValueError('Fixture invoice failure')):
                with self.assertRaisesRegex(ValueError, 'Fixture invoice failure'):
                    CheckoutService.accept(payer, warehouse.get_id(), details, fingerprint,
                                           'checkout-invoice-failure', checkout_now)
            self.assertEqual(before_customer_change, int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val()))
            self.assertEqual(before_holds, int(GDO_ShopReservation.table().select('COUNT(*)').nocache().exec().fetch_val()))
            self.assertEqual(0, int(GDO_Invoice.table().select('COUNT(*)').nocache().exec().fetch_val()))
            # Exercise the actual form actions and CSRF validation against the
            # same temporary tables, without a live HTTP server or provider.
            form_values = dict(billing_address_id=billing_card.get_id(), shipping_address_id=shipping_card.get_id(),
                               customer_type='private', warehouse=str(warehouse.get_id()),
                               request_key='checkout-request-1')
            with patch.object(Application, 'IS_HTTP', True), \
                    patch.object(Application, 'current_href', return_value='/shop.checkout.html'), \
                    patch.object(Application, 'is_unit_test', return_value=False), \
                    patch.object(Application, 'is_html', return_value=True), \
                    patch.object(Application, 'status'), \
                    patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=payer), \
                    patch('gdo.form.GDT_CSRF.Cache.get', return_value=['preview-token', 'accept-token']), \
                    patch('gdo.form.GDT_CSRF.Cache.set'), \
                    patch('gdo.shop.GDT_WarehouseSelect.GDT_WarehouseSelect.gdo_choices',
                          return_value={str(warehouse.get_id()): 'Test warehouse'}), \
                    patch('gdo.shop.method.checkout.datetime') as form_clock:
                form_clock.now.return_value = checkout_now
                review = checkout()
                review._env_user = payer
                for key, value in dict(form_values, csrf='preview-token', preview='1').items():
                    review.input(key, value)
                review.gdo_execute()
                self.assertIn('30.00', review._quote_summary)
                reviewed_fingerprint = review.parameter('fingerprint').get_val()
                self.assertEqual(fingerprint, reviewed_fingerprint)
                submit = checkout()
                submit._env_user = payer
                submit.err = MagicMock()
                for key, value in dict(form_values, csrf='accept-token', fingerprint=reviewed_fingerprint, accept='1').items():
                    submit.input(key, value)
                redirect = submit.gdo_execute()
                self.assertFalse(submit.err.called, [field.get_name() for field in submit.get_form().all_fields()
                                                     if field.has_error()])
            placed = (GDO_Order.table().select().where('order_user=12345')
                      .order('order_id DESC').first().nocache().exec().fetch_object())
            self.assertIn(f'/shop.order.{placed.get_id()}.html', redirect.get_href())
            again = CheckoutService.accept(payer, warehouse.get_id(), details, fingerprint,
                                           'checkout-request-1', checkout_now)
            self.assertEqual(placed.get_id(), again.get_id())
            source = f'shop:{placed.get_id()}'
            billing_card.save_val('address_text', 'New invoice address')
            shipping_card.save_val('address_text', 'New delivery address')
            invoice = InvoiceService.find(12345, source)
            self.assertEqual(1, int(GDO_Invoice.table().select('COUNT(*)').nocache().exec().fetch_val()))
            self.assertIsNone(InvoiceService.find(54321, source))
            invoice_snapshot = invoice.gdo_value('invoice_snapshot')
            self.assertEqual('Test Buyer', invoice_snapshot['recipient']['name'])
            self.assertEqual('Invoice address', invoice_snapshot['recipient']['address'])
            self.assertEqual('30.00', invoice_snapshot['total'])
            self.assertEqual(3, len(invoice_snapshot['lines']))
            self.assertEqual(Decimal('30.00'), Decimal(placed.gdo_val('order_price')))
            enabled_module = MagicMock()
            enabled_module.gdo_classes.return_value = [GDO_ShopPurchase]
            loader = MagicMock()
            loader.enabled.return_value = [enabled_module]
            loader.get_module.return_value = None
            with patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader):
                restored = placed.get_item()
                confirmation = ShopOrder().input('id', placed.get_id())
                confirmation._env_user = payer
                with patch.object(Application, 'IS_HTTP', True), patch.object(Application, 'header'), \
                        patch.object(GDO_ShopPurchase, 'gdo_payment_available', return_value=True):
                    page = confirmation.gdo_execute()
                self.assertEqual(3, len(page.get_fields()))
                self.assertIn(f'/billing.invoice.{invoice.get_id()}.html', page.get_fields()[1].get_href())
                self.assertIn(placed.gdo_val('order_token'), page.get_fields()[2].get_href())
            self.assertIsInstance(restored, GDO_ShopPurchase)
            self.assertEqual('Test Recipient\nTest address', restored.gdo_value('purchase_quote')['tax_context']['shipping_address'])
            card = restored.gdo_payment_description(payer, placed)
            self.assertIn('Stock reserved until:', card)
            self.assertIn('30.00', card)
            self.assertNotIn('Test address', card)
            before_count = int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val())
            with self.assertRaises(ValueError):
                CheckoutService.accept(payer, warehouse.get_id(), details, fingerprint,
                                       'checkout-request-2', checkout_now)
            after_count = int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val())
            self.assertEqual(before_count, after_count, 'failed stock reservation must roll back the order')
            with self.assertRaises(ValueError):
                CheckoutService.accept(payer, warehouse.get_id(), details, '0' * 64,
                                       'checkout-request-1', checkout_now)
            placed.save_vals({'order_processor': 'payment_paypal', 'order_remote_id': 'TESTREMOTE'})
            client = MagicMock()
            client._sandbox = False
            client.get_order.return_value = {
                'id': 'TESTREMOTE', 'intent': 'CAPTURE', 'status': 'COMPLETED',
                'purchase_units': [{'custom_id': placed.gdo_val('order_token'),
                                    'amount': {'currency_code': 'EUR', 'value': '30.00'},
                                    'payments': {'captures': [{'id': 'verified-capture-id', 'status': 'COMPLETED',
                                                               'amount': {'currency_code': 'EUR', 'value': '30.00'}}]}}],
            }
            client.verify_order.side_effect = PayPalClient.verify_order
            paypal = MagicMock()
            paypal.client.return_value = client
            paypal.journal_enabled.return_value = True
            capture_method = PayPalCapture()
            capture_method._env_user = payer
            capture_method.param_val = MagicMock(side_effect=lambda name: {'order': placed.gdo_val('order_token'),
                                                                            'token': 'TESTREMOTE', 'PayerID': None}[name])
            capture_method.msg = MagicMock()
            capture_method.err = MagicMock()
            original_order_value = GDO_Order.gdo_value
            def paypal_order_value(order, name):
                return payer if name == 'order_user' else original_order_value(order, name)
            async def inline_provider_call(function, *args, **kwargs):
                return function(*args, **kwargs)
            with patch('gdo.payment_paypal.method.capture.GDO_Order.for_user', return_value=placed), \
                    patch('gdo.payment_paypal.method.capture.module_payment_paypal.instance', return_value=paypal), \
                    patch('gdo.payment_paypal.method.capture.asyncio.to_thread', side_effect=inline_provider_call), \
                    patch('gdo.payment_paypal.method.capture.GDO_UserSetting.load_for_user', return_value={}), \
                    patch('gdo.payment_paypal.method.capture.Cache.update_for'), \
                    patch.object(GDO_Order, 'gdo_value', paypal_order_value), \
                    patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader), \
                    patch('gdo.shop.GDO_ShopPurchase.datetime') as clock:
                clock.now.return_value = checkout_now
                asyncio.run(capture_method.gdo_execute())
                asyncio.run(capture_method.gdo_execute())
            self.assertEqual('paid', placed.gdo_val('order_status'))
            self.assertEqual(1, client.get_order.call_count)
            capture_method.err.assert_not_called()
            entries = GDO_PaymentJournal.table().select().exec()
            journal = entries.fetch_assoc()
            self.assertEqual('live', journal['journal_environment'])
            self.assertEqual(Decimal('30.00'), Decimal(journal['journal_amount']))
            self.assertEqual(str(placed.get_id()), str(journal['journal_order']))
            self.assertFalse(entries.fetch_assoc())
            # Continue this same checkout into warehouse fulfilment.
            StockService.set_on_hand(warehouse.get_id(), box.get_id(), 2, checkout_now)
            purchased_line = (GDO_ShopOrderItem.table().select()
                              .where(f'order_item_order={int(placed.get_id())}').first().nocache().exec().fetch_object())
            with patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader):
                parcel = PackingService.create_package(placed.get_id(), box.get_id(),
                                                       'checkout-parcel-01', checkout_now)
                parcel2 = PackingService.create_package(placed.get_id(), box.get_id(),
                                                        'checkout-parcel-02', checkout_now)
            self.assertEqual(1, PackingService.assign_order_line(parcel.get_id(), purchased_line.get_id(), 1))
            self.assertEqual(0, PackingService.assign_order_line(parcel2.get_id(), purchased_line.get_id(), 1))
            self.assertTrue(PackingService.dispatch(parcel.get_id()))
            self.assertFalse(PackingService.dispatch(parcel.get_id()))
            self.assertTrue(PackingService.dispatch(parcel2.get_id()))
            self.assertEqual((2, 2), PackingService.shipment_progress(placed.get_id()))
            saved_order = GDO_Order.table().select().where(f'order_id={int(placed.get_id())}').first().nocache().exec().fetch_object()
            self.assertEqual(Decimal('30.00'), Decimal(saved_order.gdo_val('order_price')))
            current_product.save_val('product_price', '12')
            refund = ReturnService.record(placed.get_id(), purchased_line.get_id(), 1, 'checkout-return-01')
            repeated_refund = ReturnService.record(placed.get_id(), purchased_line.get_id(), 1, 'checkout-return-01')
            self.assertEqual(refund.get_id(), repeated_refund.get_id())
            count = (GDO_ShopReturn.table().select('COUNT(*)')
                     .where(f'return_order={int(placed.get_id())}').nocache().exec().fetch_val())
            self.assertEqual(1, int(count))
            self.assertEqual(Decimal('10.00'), Decimal(refund.gdo_val('return_net')))
            self.assertEqual(Decimal('2.00'), Decimal(refund.gdo_val('return_tax')))
            self.assertEqual('pending', refund.gdo_val('return_state'))
            self.assertEqual((2, 2), PackingService.shipment_progress(placed.get_id()))
            current_product.save_val('product_price', '10')
            CartService.change(12345, 'mug', -1)
            reward_coupon = GDO_ShopCoupon.blank({'coupon_code': 'WELCOME', 'coupon_enabled': '1', 'coupon_limit': '1'}).insert()
            CouponAdminService.set_effect(reward_coupon.get_id(), 1, 'percent', '10')
            CouponAdminService.set_effect(reward_coupon.get_id(), 2, 'fixed', '2')
            CouponAdminService.set_effect(reward_coupon.get_id(), 2, 'fixed', '2')
            CouponAdminService.set_reward(reward_coupon.get_id(), other.get_id(), 1, '0')
            CouponAdminService.remove(reward_coupon.get_id(), other.get_id(), 'reward')
            CouponAdminService.set_reward(reward_coupon.get_id(), other.get_id(), 1, '0')
            show = coupon_show()
            show.param_value = MagicMock(return_value=reward_coupon)
            show.t = MagicMock(side_effect=lambda key, args: key + ':' + ','.join(map(str, args)))
            show.reply = MagicMock()
            with patch.object(Application, 'IS_HTTP', False):
                show.gdo_execute()
            shown = show.reply.call_args.args[1][0]
            self.assertIn('shop_coupon_summary:WELCOME', shown)
            self.assertLess(shown.index(',1,percent,'), shown.index(',2,fixed,'))
            self.assertIn(f'shop_coupon_item_row:{other.get_id()},1,', shown)
            with patch.object(Application, 'IS_HTTP', True), \
                    patch('gdo.shop.method.coupon_show.href', return_value='/action') as links:
                card = show.gdo_execute().render_html()
            self.assertIn('<h1>WELCOME</h1>', card)
            self.assertIn('1 × Plate', card)
            self.assertIn('shop_coupon_free', card)
            self.assertIn('−10.00%', card)
            self.assertIn('−2.00 EUR', card)
            removal_routes = [call.kwargs.get('positional') for call in links.call_args_list
                              if call.args[:2] == ('shop', 'coupon_entry_remove')]
            self.assertEqual(3, len(removal_routes))
            self.assertIn((int(reward_coupon.get_id()), 'reward', int(other.get_id())), removal_routes)
            self.assertEqual(2, sum(route[1] == 'effect' for route in removal_routes))
            StockService.set_on_hand(warehouse_b.get_id(), other.get_id(), 1, checkout_now)
            coupon_details = details | {'coupon': 'WELCOME'}
            coupon_quote = CheckoutService.calculate(cart, payer, coupon_details, checkout_now)
            coupon_fp = QuoteService.fingerprint(coupon_quote, warehouse_b.get_id())
            self.assertEqual('14.40', coupon_quote['total'])
            self.assertTrue(any(line.get('coupon_reward') for line in coupon_quote['lines']))
            coupon_order = CheckoutService.accept(payer, warehouse_b.get_id(), coupon_details, coupon_fp,
                                                   'checkout-coupon-1', checkout_now)
            coupon_use = (GDO_ShopCouponUse.table().select().where(f'cu_order={int(coupon_order.get_id())}')
                          .first().nocache().exec().fetch_object())
            self.assertEqual(int(reward_coupon.get_id()), int(coupon_use.gdo_val('cu_coupon')))
            held = (GDO_ShopReservation.table().select().where(f'reservation_order={int(coupon_order.get_id())}')
                    .nocache().exec())
            self.assertIsNotNone(held.fetch_object())
            self.assertIsNotNone(held.fetch_object())
            warehouse_c = GDO_ShopWarehouse.blank({'warehouse_name': 'C', 'warehouse_active': '1'}).insert()
            StockService.set_on_hand(warehouse_c.get_id(), product.get_id(), 1, checkout_now)
            StockService.set_on_hand(warehouse_c.get_id(), other.get_id(), 1, checkout_now)
            second_fp = QuoteService.fingerprint(coupon_quote, warehouse_c.get_id())
            before = int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val())
            with self.assertRaises(ValueError):
                CheckoutService.accept(payer, warehouse_c.get_id(), coupon_details, second_fp,
                                       'coupon-second-req1', checkout_now)
            self.assertEqual(before, int(GDO_Order.table().select('COUNT(*)').nocache().exec().fetch_val()))
            later_checkout = checkout_now + timedelta(minutes=16)
            second_order = CheckoutService.accept(payer, warehouse_c.get_id(), coupon_details, second_fp,
                                                  'coupon-second-req1', later_checkout)
            original_value = GDO_Order.gdo_value
            def value_with_test_user(order, name):
                return payer if name == 'order_user' else original_value(order, name)
            with patch.object(GDO_Order, 'gdo_value', value_with_test_user), \
                    patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader), \
                    patch('gdo.shop.GDO_ShopPurchase.datetime') as clock:
                clock.now.return_value = later_checkout
                self.assertFalse(asyncio.run(coupon_order.complete('coupon-capture-a', processor='test')))
                self.assertFalse(asyncio.run(coupon_order.complete('coupon-capture-a', processor='test')))
                self.assertTrue(asyncio.run(second_order.complete('coupon-capture-b', processor='test')))
                self.assertFalse(asyncio.run(second_order.complete('coupon-capture-b', processor='test')))
            self.assertEqual('needs_review', coupon_order.gdo_val('order_status'))
            self.assertEqual('paid', second_order.gdo_val('order_status'))
            StockService.set_on_hand(warehouse_c.get_id(), box.get_id(), 1, later_checkout)
            with patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader):
                with self.assertRaises(ValueError):
                    PackingService.create_package(coupon_order.get_id(), box.get_id(),
                                                  'late-coupon-parcel', later_checkout)
                winner_parcel = PackingService.create_package(second_order.get_id(), box.get_id(),
                                                               'winner-coupon-parcel', later_checkout)
            winner_line = (GDO_ShopOrderItem.table().select()
                           .where(f'order_item_order={int(second_order.get_id())} AND '
                                  f'order_item_product={int(product.get_id())}')
                           .first().nocache().exec().fetch_object())
            self.assertEqual(0, PackingService.assign_order_line(winner_parcel.get_id(), winner_line.get_id(), 1))
            self.assertTrue(PackingService.dispatch(winner_parcel.get_id()))
            self.assertEqual((1, 2), PackingService.shipment_progress(second_order.get_id()))
            self.assertEqual((0, 2), PackingService.shipment_progress(coupon_order.get_id()))
            listing = ShopOrders()
            listing._env_user = payer
            result = listing.gdo_table_query().nocache().exec()
            seen = []
            while (listed := result.fetch_object()) is not None:
                seen.append(int(listed.get_id()))
            self.assertIn(int(placed.get_id()), seen)
            self.assertIn(int(coupon_order.get_id()), seen)
            self.assertNotIn(int(first.get_id()), seen)
            listing._env_user = MagicMock()
            listing._env_user.get_id.return_value = '54321'
            self.assertIsNone(listing.gdo_table_query().nocache().exec().fetch_object())
            download = SlugService.create({'product_slug': 'download', 'product_name': 'Download',
                                           'product_price': '2', 'product_tax_category': 'standard',
                                           'product_published': '1', 'product_catalogue': '1',
                                           'product_packaging': '0', 'product_needs_shipping': '0'})
            CartService.change(54321, 'download', 1)
            digital_user = MagicMock()
            digital_user.get_id.return_value = '54321'
            digital_user.get_lang_iso.return_value = 'en'
            digital_cart = GDO_ShopCart.blank({'cart_owner': '54321'})
            digital_details = {'billing_name': 'Digital Buyer', 'billing_address': 'Invoice address',
                               'billing_country': 'DE', 'customer_type': 'private'}
            from gdo.shop.method.coupon_create import coupon_create
            command = coupon_create()
            command._env_user = staff
            command.has_permission = MagicMock(return_value=True)
            command._raw_args.add_cli_line(['COLLATZ', '50%'])
            command.reply = MagicMock()
            command.gdo_execute()
            digital_details['coupon'] = 'COLLATZ'
            digital_quote = CheckoutService.calculate(digital_cart, digital_user, digital_details, checkout_now)
            self.assertEqual(Decimal('1'), Decimal(digital_quote['discount']))
            digital_fp = QuoteService.fingerprint(digital_quote, None)
            digital_order = CheckoutService.accept(digital_user, None, digital_details, digital_fp,
                                                   'digital-checkout-01', checkout_now)
            self.assertIsNone(GDO_ShopReservation.table().select()
                              .where(f'reservation_order={int(digital_order.get_id())}')
                              .first().nocache().exec().fetch_object())
            def digital_hold():
                return GDO_ShopCouponUse.table().get_by_id(digital_order.get_id()).gdo_val('cu_state')
            self.assertEqual('held', digital_hold())
            with patch.object(GDO_Order, 'gdo_value', lambda order, name:
                              digital_user if name == 'order_user' else original_value(order, name)), \
                    patch('gdo.payment.GDO_Order.ModuleLoader.instance', return_value=loader), \
                    patch('gdo.shop.GDO_ShopPurchase.datetime') as clock:
                clock.now.return_value = checkout_now
                self.assertFalse(digital_order.get_item().gdo_needs_shipping(digital_order))
                self.assertTrue(asyncio.run(digital_order.complete('digital-capture-01', processor='test')))
            self.assertEqual('paid', digital_order.gdo_val('order_status'))
            self.assertEqual('consumed', digital_hold())
            test_payment = module_payment()
            test_values = {'payment_mode': 'sandbox'}
            config.sandbox_product_id.return_value = int(download.get_id())
            digital_user.is_authenticated.return_value = True
            digital_user.is_system.return_value = False
            digital_user.is_staff.return_value = True
            sandbox_details = {'billing_country': 'DE', 'customer_type': 'private'}
            with patch.object(module_payment, 'instance', return_value=test_payment), \
                    patch.object(test_payment, 'get_config_val', side_effect=test_values.get), \
                    patch.object(InvoiceService, 'issue') as issue, \
                    patch.object(ReservationService, 'reserve') as reserve:
                digital_user.is_staff.return_value = False
                with self.assertRaisesRegex(ValueError, 'Shop is not open yet'):
                    CheckoutService.accept(digital_user, None, sandbox_details, '0' * 64,
                                           'public-closed-test', checkout_now)
                digital_user.is_staff.return_value = True
                quote = CheckoutService.calculate(digital_cart, digital_user, sandbox_details, checkout_now)
                self.assertEqual('sandbox', quote['payment_environment'])
                with self.assertRaises(ValueError):
                    CheckoutService.calculate(digital_cart, digital_user, dict(sandbox_details, coupon='WELCOME'),
                                              checkout_now)
                fp = QuoteService.fingerprint(quote, None)
                test_order = CheckoutService.accept(digital_user, None, sandbox_details, fp,
                                                    'sandbox-checkout-01', checkout_now)
                issue.assert_not_called()
                reserve.assert_not_called()
                self.assertEqual('sandbox', test_order.payment_environment())
                with self.assertRaises(ValueError):
                    asyncio.run(test_order.complete('wrong-live-capture'))
                with patch.object(GDO_Order, 'get_item') as fulfil:
                    self.assertTrue(asyncio.run(test_order.complete('synthetic-capture', environment='sandbox')))
                    self.assertFalse(asyncio.run(test_order.complete('synthetic-capture', environment='sandbox')))
                    fulfil.assert_not_called()
                self.assertEqual('paid', test_order.gdo_val('order_status'))
                self.assertIsNone(InvoiceService.find(54321, f'shop:{test_order.get_id()}'))
                with self.assertRaises(ValueError):
                    PackingService.create_package(test_order.get_id(), box.get_id(),
                                                  'sandbox-parcel-01', checkout_now)
        with self.assertRaises(ValueError):
            PackingService.assign_order_line(parcel_b.get_id(), line.get_id(), 2)
        self.assertEqual(0, PackingService.assign_order_line(parcel_b.get_id(), line.get_id(), 1))
        parcel_a = GDO_ShopPackage.table().select().where(f'package_id={int(parcel_a.get_id())}').first().nocache().exec().fetch_object()
        parcel_b = GDO_ShopPackage.table().select().where(f'package_id={int(parcel_b.get_id())}').first().nocache().exec().fetch_object()
        self.assertEqual(750, int(float(parcel_a.gdo_val('package_weight'))))
        self.assertEqual(450, int(float(parcel_b.gdo_val('package_weight'))))
        packed = (GDO_ShopPackageItem.table().select().where(f'pi_package={int(parcel_a.get_id())}')
                  .first().nocache().exec().fetch_object())
        self.assertEqual(2, int(packed.gdo_val('pi_quantity')))
        self.assertEqual(1, PackingService.unassign_order_line(parcel_a.get_id(), line.get_id(), 1))
        unpacked = GDO_ShopPackage.table().select().where(f'package_id={int(parcel_a.get_id())}').first().nocache().exec().fetch_object()
        self.assertEqual(450, int(float(unpacked.gdo_val('package_weight'))))
        self.assertEqual(0, PackingService.assign_order_line(parcel_a.get_id(), line.get_id(), 1))
        self.assertTrue(PackingService.dispatch(parcel_a.get_id()))
        self.assertFalse(PackingService.dispatch(parcel_a.get_id()))
        with self.assertRaises(ValueError):
            PackingService.cancel_empty_package(parcel_a.get_id(), datetime.now(timezone.utc))
        self.assertEqual((2, 3), PackingService.shipment_progress(pack_order.get_id()))
        self.assertIn('packed 1, dispatched 2, left to pack 0', packing.summary(int(pack_order.get_id())))
        returned = ReturnService.record(pack_order.get_id(), line.get_id(), 1, 'return-request-01')
        repeated = ReturnService.record(pack_order.get_id(), line.get_id(), 1, 'return-request-01')
        self.assertEqual(returned.get_id(), repeated.get_id())
        self.assertEqual('pending', returned.gdo_val('return_state'))
        self.assertEqual('10.00', returned.gdo_val('return_net'))
        self.assertEqual('2.00', returned.gdo_val('return_tax'))
        recorded_at = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
        self.assertTrue(ReturnService.record_external_refund(returned.get_id(), 101, 'receipt-123', recorded_at))
        self.assertFalse(ReturnService.record_external_refund(returned.get_id(), 102, 'receipt-123',
                                                               recorded_at + timedelta(hours=1)))
        with self.assertRaises(ValueError):
            ReturnService.record_external_refund(returned.get_id(), 101, 'different-receipt', recorded_at)
        saved_return = (GDO_ShopReturn.table().select().where(f'return_id={int(returned.get_id())}')
                        .first().nocache().exec().fetch_object())
        self.assertEqual('refund_recorded', saved_return.gdo_val('return_state'))
        self.assertEqual('101', saved_return.gdo_val('return_recorded_by'))
        self.assertTrue(str(saved_return.gdo_val('return_recorded_at')).startswith('2026-11-27 18:00:00'))
        self.assertEqual((2, 3), PackingService.shipment_progress(pack_order.get_id()))
        with self.assertRaises(ValueError):
            ReturnService.record(pack_order.get_id(), line.get_id(), 2, 'return-request-02')
        self.assertIn('packed 1, dispatched 2, left to pack 0', packing.summary(int(pack_order.get_id())))
        with self.assertRaises(ValueError):
            PackingService.unassign_order_line(parcel_a.get_id(), line.get_id(), 1)
        with self.assertRaises(ValueError):
            PackingService.assign_order_line(parcel_a.get_id(), line.get_id(), 1)
        self.assertTrue(PackingService.dispatch(parcel_b.get_id()))
        self.assertEqual((3, 3), PackingService.shipment_progress(pack_order.get_id()))
        unknown_cost_box = SlugService.create({'product_slug': 'unknown-cost-box', 'product_name': 'Box without cost',
            'product_price': '1', 'product_published': '0', 'product_catalogue': '0', 'product_packaging': '1'})
        StockService.set_on_hand(warehouse.get_id(), unknown_cost_box.get_id(), 1, datetime.now(timezone.utc))
        with patch.object(GDO_Order, 'get_item', return_value=paid_purchase):
            unknown_cost_parcel = PackingService.create_package(pack_order.get_id(), unknown_cost_box.get_id(),
                                                                 'unknown-cost-box-1', datetime.now(timezone.utc))
        saved_unknown_cost = (GDO_ShopPackage.table().select().where(f'package_id={int(unknown_cost_parcel.get_id())}')
                              .first().nocache().exec().fetch_object())
        self.assertIsNone(saved_unknown_cost.gdo_val('package_cost'))
