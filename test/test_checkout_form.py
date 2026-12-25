from unittest.mock import MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.form.GDT_Form import GDT_Form
from gdo.shop.method.checkout import checkout
from gdo.shop.GDT_WarehouseSelect import GDT_WarehouseSelect
from gdotest.TestUtil import GDOTestCase


class CheckoutFormTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        patcher = patch('gdo.address.GDT_AddressSelect.GDT_AddressSelect.gdo_choices',
                        return_value={'11': 'Buyer', '12': 'Recipient'})
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch('gdo.shop.method.checkout.GDO_Address.for_owner', side_effect=self.saved_address)
        self.for_owner = patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def saved_address(user, address_id):
        postal = {'11': {'name': 'Test Buyer', 'address': 'Invoice address', 'country': 'DE'},
                  '12': {'name': 'Recipient', 'address': 'Example 1', 'country': 'DE'}}.get(address_id)
        if postal is not None:
            address = MagicMock()
            address.postal_snapshot.return_value = postal
            return address

    def test_http_form_has_csrf_and_separate_actions(self):
        with patch.object(Application, 'IS_HTTP', True):
            form = GDT_Form()
            checkout().env_user(MagicMock()).gdo_create_form(form)
        self.assertIsNotNone(form.get_field('csrf'))
        self.assertIsNotNone(form.get_field('fingerprint'))
        self.assertIsNotNone(form.get_field('request_key'))
        self.assertEqual(2, len(form.actions().get_fields()))
        self.assertTrue(checkout.gdo_needs_authentication(None))
        self.assertFalse(checkout.gdo_in_channels(None))
        self.assertFalse(checkout.gdo_transactional(None))

    def test_warehouse_choice_requires_an_exact_active_id(self):
        with patch.object(GDT_WarehouseSelect, 'gdo_choices', return_value={'3': 'Main', '31': 'Other'}):
            field = GDT_WarehouseSelect('warehouse').not_null()
            self.assertTrue(field.validate('3'))
            self.assertFalse(field.validate('30'))

    def test_sandbox_form_does_not_collect_address_coupon_or_warehouse(self):
        with patch.object(Application, 'IS_HTTP', True), \
                patch('gdo.shop.method.checkout.CheckoutService.checkout_environment', return_value='sandbox'):
            form = GDT_Form()
            method = checkout().env_user(MagicMock())
            method.gdo_create_form(form)
            self.assertIsNotNone(form.get_field('csrf'))
            for name in ('billing_address_id', 'shipping_address_id', 'warehouse', 'coupon'):
                self.assertIsNone(form.get_field(name))
            self.assertEqual({'billing_country': 'DE', 'customer_type': 'private'}, method._details())

    def test_preview_uses_server_quote_and_sets_fingerprint(self):
        method = checkout()
        method._env_user = MagicMock()
        method.param_val = MagicMock(return_value='3')
        method._details = MagicMock(return_value={'billing_country': 'DE'})
        field = MagicMock()
        method.parameter = MagicMock(return_value=field)
        method.render_page = MagicMock()
        quote = {'lines': [{'name': 'Mug', 'quantity': 1, 'unit_price': '10.00', 'net': '10.00', 'discount': '1.00',
                            'total': '10.80', 'tax': '1.80'}],
                 'subtotal': '10.00', 'discount': '1.00', 'total': '10.80', 'tax': '1.80',
                 'tax_context': {'shipping_address': 'Example 1', 'shipping_country': 'DE',
                                 'billing_country': 'DE', 'customer_type': 'private'}}
        with patch('gdo.shop.method.checkout.GDO_ShopCart.blank'), \
                patch('gdo.shop.method.checkout.CheckoutService.calculate', return_value=quote), \
                patch('gdo.shop.method.checkout.QuoteService.fingerprint', return_value='f' * 64):
            method.preview()
        field.val.assert_called_once_with('f' * 64)
        self.assertIn('10.80', method._quote_summary)
        self.assertIn('discount 1.00', method._quote_summary)
        self.assertIn('Deliver to: Example 1 (DE)', method._quote_summary)
        self.assertIn('cart stays unchanged', method._quote_summary)

    def test_free_gift_preview_explains_immediate_redemption(self):
        method = checkout().env_user(MagicMock())
        form = GDT_Form()
        method.gdo_create_form(form)
        method.get_form = MagicMock(return_value=form)
        method.parameter = MagicMock()
        method._details = MagicMock(return_value={'coupon': 'GIFT'})
        method._warehouse = MagicMock(return_value=None)
        method.render_page = MagicMock()
        quote = {'coupon': {'id': 1}, 'total': '0.00', 'tax_context': {
            'billing_country': 'DE', 'customer_type': 'private'}}
        with patch('gdo.shop.method.checkout.GDO_ShopCart.blank'), \
                patch('gdo.shop.method.checkout.CheckoutService.calculate', return_value=quote), \
                patch('gdo.shop.method.checkout.QuoteService.describe', return_value='Gift'), \
                patch('gdo.shop.method.checkout.QuoteService.fingerprint', return_value='f' * 64):
            method.preview()
        self.assertIn('No payment is needed', method._quote_summary)

    def test_accept_delegates_and_redirects_to_order_confirmation(self):
        method = checkout()
        method._env_user = MagicMock()
        method.param_val = MagicMock(side_effect=lambda name: {'warehouse': '3', 'fingerprint': 'f' * 64,
                                                                'request_key': 'request-123456789'}[name])
        method._details = MagicMock(return_value={'billing_country': 'DE'})
        order = MagicMock()
        order.get_id.return_value = '21'
        with patch('gdo.shop.method.checkout.CheckoutService.accept', return_value=order) as accept, \
                patch('gdo.shop.method.checkout.href', return_value='/shop.order.21.html') as make_href, \
                patch('gdo.shop.method.checkout.GDT_Redirect') as redirect:
            method.accept()
        self.assertEqual(3, accept.call_args.args[1])
        make_href.assert_called_once_with('shop', 'order', positional=('21',))
        redirect.return_value.href.assert_called_once_with('/shop.order.21.html')

    def test_review_escapes_delivery_address_and_product_text(self):
        method = checkout()
        method._quote_summary = 'Deliver to: <script>bad</script>'
        method.get_form = MagicMock(return_value=GDT_Form())
        panel = method.render_page()
        html = panel.get_fields()[0].render_html()
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_http_accept_preserves_hidden_quote_and_request_key(self):
        method = checkout()
        method._env_user = MagicMock()
        submitted = {'billing_address_id': '11', 'shipping_address_id': '12', 'customer_type': 'private',
                     'coupon': '', 'warehouse': '3',
                     'fingerprint': 'f' * 64, 'request_key': 'request-123456789', 'accept': '1'}
        for name, value in submitted.items():
            method.input(name, value)
        order = MagicMock()
        order.gdo_val.return_value = 'token'
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application, 'current_href', return_value='/shop.checkout.html'), \
                patch('gdo.shop.GDT_WarehouseSelect.GDT_WarehouseSelect.gdo_choices', return_value={'3': 'Main'}), \
                patch.object(GDT_Form, 'validate', return_value=True), \
                patch('gdo.shop.method.checkout.CheckoutService.accept', return_value=order) as accept, \
                patch('gdo.shop.method.checkout.href', return_value='/payment'):
            method.gdo_execute()
        self.assertEqual('f' * 64, accept.call_args.args[3])
        self.assertEqual('request-123456789', accept.call_args.args[4])
        self.assertEqual('Example 1', accept.call_args.args[2]['shipping_address'])
        self.assertEqual('Recipient', accept.call_args.args[2]['shipping_name'])
        self.assertEqual('Invoice address', accept.call_args.args[2]['billing_address'])
        self.assertEqual(['11', '12'], [entry.args[1] for entry in self.for_owner.call_args_list])

    def test_accept_stops_if_saved_address_is_not_owned(self):
        method = checkout().env_user(MagicMock())
        method.param_val = MagicMock(side_effect={'warehouse': None, 'billing_address_id': '99'}.__getitem__)
        method.err = MagicMock()
        with patch('gdo.shop.method.checkout.CheckoutService.accept') as accept:
            method.accept()
        accept.assert_not_called()
        method.err.assert_called_once_with('shop_checkout_unavailable')

    def test_http_accept_rejects_invalid_csrf_before_reserving(self):
        method = checkout()
        user = MagicMock()
        user.is_authenticated.return_value = True
        method._env_user = user
        method.err = MagicMock()
        for name, value in {'billing_address_id': '11', 'shipping_address_id': '12', 'customer_type': 'private',
                            'warehouse': '3', 'fingerprint': 'f' * 64,
                            'request_key': 'request-123456789', 'accept': '1', 'csrf': 'bad'}.items():
            method.input(name, value)
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application, 'current_href', return_value='/shop.checkout.html'), \
                patch.object(Application, 'is_unit_test', return_value=False), \
                patch.object(Application, 'is_html', return_value=True), \
                patch.object(Application, 'status'), \
                patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=user), \
                patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']), \
                patch('gdo.form.GDT_CSRF.Cache.set'), \
                patch('gdo.shop.GDT_WarehouseSelect.GDT_WarehouseSelect.gdo_choices', return_value={'3': 'Main'}), \
                patch('gdo.shop.method.checkout.CheckoutService.accept') as accept:
            method.gdo_execute()
        accept.assert_not_called()

    def test_http_accept_with_valid_csrf_reaches_reservation_service(self):
        method = checkout()
        user = MagicMock()
        user.is_authenticated.return_value = True
        method._env_user = user
        method.err = MagicMock()
        for name, value in {'billing_address_id': '11', 'shipping_address_id': '12', 'customer_type': 'private',
                            'warehouse': '3', 'fingerprint': 'f' * 64,
                            'request_key': 'request-123456789', 'accept': '1', 'csrf': 'valid'}.items():
            method.input(name, value)
        order = MagicMock()
        order.gdo_val.return_value = 'token'
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application, 'current_href', return_value='/shop.checkout.html'), \
                patch.object(Application, 'is_unit_test', return_value=False), \
                patch.object(Application, 'is_html', return_value=True), \
                patch.object(Application, 'status'), \
                patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=user), \
                patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']), \
                patch('gdo.form.GDT_CSRF.Cache.set'), \
                patch('gdo.shop.GDT_WarehouseSelect.GDT_WarehouseSelect.gdo_choices', return_value={'3': 'Main'}), \
                patch('gdo.shop.method.checkout.CheckoutService.accept', return_value=order) as accept, \
                patch('gdo.shop.method.checkout.href', return_value='/payment'):
            method.gdo_execute()
        accept.assert_called_once()
