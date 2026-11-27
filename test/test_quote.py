from gdotest.TestUtil import GDOTestCase
from gdo.shop.QuoteService import QuoteService
from gdo.shop.CheckoutService import CheckoutService
from gdo.tax.TaxApi import UnsupportedTax
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.shop.method.quote import quote
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone


class QuoteTest(GDOTestCase):
    def setUp(self):
        self.context = dict(seller_country='DE', seller_registration='DE123', customer_type='private',
                            billing_country='DE', shipping_country='DE', tax_date='2026-11-27')
        self.rule = dict(id='42', rate='20', effective_from='2026-01-01', product_category='standard')
        self.line = dict(product_id=7, name='Mug', quantity=2, unit_price='10',
                         tax_category='standard', product_type='physical')

    def test_snapshot_and_fictional_rate(self):
        quote = QuoteService.calculate([self.line], self.context, [self.rule])
        self.assertEqual(('20.00', '4.00', '24.00'), (quote['subtotal'], quote['tax'], quote['total']))
        self.rule['rate'] = '99'
        self.line['name'] = 'Changed'
        self.assertEqual('20', quote['lines'][0]['tax_rule']['rate'])
        self.assertEqual('Mug', quote['lines'][0]['name'])

    def test_fingerprint_binds_price_and_warehouse(self):
        quote = QuoteService.calculate([self.line], self.context, [self.rule])
        fingerprint = QuoteService.fingerprint(quote, 1)
        self.assertEqual(fingerprint, QuoteService.fingerprint(dict(reversed(list(quote.items()))), 1))
        self.assertNotEqual(fingerprint, QuoteService.fingerprint(quote, 2))
        quote['total'] = '0.00'
        self.assertNotEqual(fingerprint, QuoteService.fingerprint(quote, 1))

    def test_unsupported_and_invalid_lines_fail(self):
        with self.assertRaises(UnsupportedTax):
            QuoteService.calculate([self.line], self.context, [])
        with self.assertRaises(UnsupportedTax):
            QuoteService.calculate([self.line], self.context | {'billing_country': 'FR'}, [self.rule])
        for update in ({'quantity': -1}, {'quantity': True}, {'unit_price': 'NaN'}, {'tax_category': ''}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                QuoteService.calculate([self.line | update], self.context, [self.rule])

    def test_rounds_tax_per_line(self):
        quote = QuoteService.calculate([self.line | {'unit_price': '0.025', 'quantity': 1}], self.context, [self.rule])
        self.assertEqual(('0.03', '0.01', '0.04'), (quote['subtotal'], quote['tax'], quote['total']))

    def test_ordered_coupon_effects_change_taxable_amount(self):
        effects = [{'type': 'percent', 'value': '10'}, {'type': 'fixed', 'value': '5'}]
        quote = QuoteService.calculate([self.line], self.context, [self.rule], effects)
        self.assertEqual(('20.00', '7.00', '2.60', '15.60'),
                         (quote['subtotal'], quote['discount'], quote['tax'], quote['total']))
        self.assertEqual('13.00', quote['lines'][0]['taxable'])
        breakdown = QuoteService.describe(quote)
        self.assertIn('Mug × 2 at 10 EUR: net 20.00 EUR, discount 7.00 EUR, tax 2.60 EUR, total 15.60 EUR', breakdown)
        self.assertIn('Subtotal: 20.00 EUR; discount: 7.00 EUR; tax: 2.60 EUR; total: 15.60 EUR', breakdown)

    def test_coupon_cannot_reduce_below_zero(self):
        quote = QuoteService.calculate([self.line], self.context, [self.rule], [{'type': 'fixed', 'value': '50'}])
        self.assertEqual(('20.00', '0.00'), (quote['discount'], quote['total']))
        for effect in ({'type': 'percent', 'value': '101'}, {'type': 'fixed', 'value': '0.001'},
                       {'type': 'gift', 'value': '0'}):
            with self.subTest(effect=effect), self.assertRaises(ValueError):
                QuoteService.calculate([self.line], self.context, [self.rule], [effect])

    def test_physical_order_has_explicit_charges_and_tax(self):
        charges = [dict(charge_code='packaging', name='Packing', quantity=1, unit_price='1',
                        tax_category='standard', product_type='physical'),
                   dict(charge_code='shipping', name='Delivery', quantity=1, unit_price='4',
                        tax_category='standard', product_type='physical')]
        quote = QuoteService.calculate([self.line], self.context, [self.rule], charges=charges)
        self.assertEqual(('25.00', '5.00', '30.00'), (quote['subtotal'], quote['tax'], quote['total']))
        discounted = QuoteService.calculate([self.line], self.context, [self.rule],
                                             [{'type': 'percent', 'value': '10'}], charges=charges)
        self.assertEqual(('2.00', '27.60'), (discounted['discount'], discounted['total']))
        self.assertEqual('0.00', discounted['lines'][1]['discount'])
        with self.assertRaises(ValueError):
            QuoteService.calculate([self.line], self.context, [self.rule], charges=[charges[0], charges[0]])

    def test_customer_preview_uses_server_context_and_rules(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        method = quote()
        method._env_user = MagicMock()
        method._env_user.get_id.return_value = '1'
        method.param_val = MagicMock(side_effect=lambda key: {'billing_country': 'de', 'shipping_country': 'de',
                                                              'customer_type': 'private'}[key])
        method.t = MagicMock(side_effect=lambda key, args: key + ': ' + ','.join(map(str, args)))
        method.reply = MagicMock()
        cart = MagicMock()
        cart.gdo_order_items.return_value = [self.line]
        module = MagicMock()
        config = {'shop_seller_registration': 'DE123', 'shop_shipping_amount': '4',
                  'shop_packaging_amount': '1', 'shop_shipping_tax_category': 'standard',
                  'shop_packaging_tax_category': 'standard'}
        module.get_config_val.side_effect = lambda key: config[key]
        with patch('gdo.shop.method.quote.GDO_ShopCart.blank', return_value=cart), \
                patch('gdo.shop.method.quote.module_shop.instance', return_value=module), \
                patch('gdo.shop.method.quote.TaxApi.stored_rules', return_value=[self.rule]):
            method.gdo_execute()
        self.assertIn('30.00', method.reply.call_args.args[1][0])
        self.assertTrue(method.gdo_needs_authentication())
        self.assertFalse(method.gdo_in_channels())

    def test_physical_preview_rejects_unconfigured_charge(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        method = quote()
        method._env_user = MagicMock()
        method._env_user.get_id.return_value = '1'
        method.param_val = MagicMock(side_effect=lambda key: {'billing_country': 'DE', 'shipping_country': 'DE',
                                                              'customer_type': 'private'}[key])
        method.err = MagicMock()
        cart = MagicMock()
        cart.gdo_order_items.return_value = [self.line]
        module = MagicMock()
        module.get_config_val.side_effect = lambda key: 'DE123' if key == 'shop_seller_registration' else None
        with patch('gdo.shop.method.quote.GDO_ShopCart.blank', return_value=cart), \
                patch('gdo.shop.method.quote.module_shop.instance', return_value=module):
            method.gdo_execute()
        method.err.assert_called_once_with('shop_quote_charges_unconfigured')

    def test_checkout_never_trusts_claimed_vat_verification(self):
        cart = MagicMock()
        cart.gdo_order_items.return_value = [self.line]
        module = MagicMock()
        values = {'shop_seller_registration': 'DE123', 'shop_shipping_amount': '0',
                  'shop_packaging_amount': '0', 'shop_shipping_tax_category': 'standard',
                  'shop_packaging_tax_category': 'standard'}
        module.get_config_val.side_effect = values.__getitem__
        details = {'billing_country': 'DE', 'shipping_country': 'DE', 'customer_type': 'company',
                   'shipping_address': 'Test', 'verified_tax_id': True}
        rule = self.rule | {'requires_verified_tax_id': True}
        with patch('gdo.shop.CheckoutService.module_shop.instance', return_value=module), \
                patch('gdo.shop.CheckoutService.TaxApi.stored_rules', return_value=[rule]):
            with self.assertRaises(UnsupportedTax):
                CheckoutService.calculate(cart, MagicMock(), details, datetime(2026, 11, 27, tzinfo=timezone.utc))
