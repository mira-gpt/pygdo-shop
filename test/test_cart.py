from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.shop.CartService import CartService
from gdo.shop.method.add import add
from gdo.shop.method.cart import cart
from gdo.shop.method.cart_pdf import cart_pdf
from gdo.shop.method.remove import remove
from gdo.shop.method.search import search
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.base.ParseArgs import ParseArgs
from gdo.base.Trans import Trans


class CartTest(GDOTestCase):
    def test_cart_page_metadata_is_localized(self):
        Application.mode(Mode.render_html)
        lang_dir = Path(__file__).resolve().parents[1] / 'lang'
        english = {}
        with patch.object(Trans, 'EN', english), patch.object(Trans, 'CACHE', {'en': english}), \
                patch.object(cart, 'gdo_module', return_value=MagicMock(get_name='shop')):
            for iso, title, description in (
                ('en', 'Shopping cart', 'Review the products in your cart.'),
                ('de', 'Warenkorb', 'Produkte im Warenkorb ansehen.'),
            ):
                with self.subTest(language=iso), Trans(iso):
                    Trans._load_file(str(lang_dir / f'shop_{iso}.toml'))
                    method = cart()
                    self.assertEqual(title, method.gdo_render_title())
                    self.assertEqual(description, method.gdo_render_descr())
                    method._line_item_count = 2
                    self.assertEqual(f'{title} (2)', method.gdo_render_title())

    def test_add_page_labels_are_localized(self):
        Application.mode(Mode.render_html)
        lang_dir = Path(__file__).resolve().parents[1] / 'lang'
        english = {}
        with patch.object(Trans, 'EN', english), patch.object(Trans, 'CACHE', {'en': english}), \
                patch.object(add, 'gdo_module', return_value=MagicMock(get_name='shop')):
            for iso, title, labels in (
                ('en', 'Add to cart', ['Product', 'Quantity']),
                ('de', 'In den Warenkorb', ['Produkt', 'Menge']),
            ):
                with self.subTest(language=iso), Trans(iso):
                    Trans._load_file(str(lang_dir / f'shop_{iso}.toml'))
                    method = add()
                    self.assertEqual(title, method.gdo_render_title())
                    self.assertEqual(labels, [field.render_label() for field in method.gdo_parameters()])
                    self.assertEqual(title, method.gdo_submit_button().render_text())

    def test_cart_title_counts_rows_not_units_or_subtotal(self):
        Application.mode(Mode.render_cli)
        method = cart()
        method._env_user = MagicMock()
        method._env_user.get_id.return_value = '42'
        method.reply = MagicMock()
        method.t = MagicMock(return_value='line')
        product = MagicMock()
        product.gdo_val.side_effect = {'product_published': '1', 'product_catalogue': '1',
                                       'product_name': 'Mug', 'product_slug': 'mug', 'product_price': '3.00'}.__getitem__
        row = MagicMock()
        row.gdo_val.side_effect = {'item_product': '1', 'item_quantity': '5'}.__getitem__
        unavailable = MagicMock()
        unavailable.gdo_val.return_value = '2'
        with patch.object(Application, 'IS_HTTP', False), \
                patch('gdo.base.Method.t', return_value='Shopping cart'), \
                patch.object(cart, 'gdo_module', return_value=MagicMock(get_name='shop')), \
                patch('gdo.shop.method.cart.GDO_ShopCartItem.table') as items, \
                patch('gdo.shop.method.cart.GDO_ShopProduct.table') as products:
            query = items.return_value.select.return_value.where.return_value.order.return_value.nocache.return_value.exec.return_value
            query.fetch_object.side_effect = [row, unavailable, None, None]
            products.return_value.get_by_id.side_effect = [product, None]
            method.gdo_execute()
            self.assertEqual('Shopping cart (2)', method.gdo_render_title())
            method.gdo_execute()
            self.assertEqual('Shopping cart (0)', method.gdo_render_title())

    def test_positional_route_prefills_actual_form_fields(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        with patch.object(Application, 'IS_HTTP', False):
            for cls, name, value in [(add, 'product', 'blue-mug'),
                                     (remove, 'product', 'blue-mug'),
                                     (search, 'search', 'blue mug')]:
                with self.subTest(method=cls.__name__):
                    method = cls()
                    method._raw_args.pargs = [value]
                    parameters = method.parameters()
                    self.assertEqual(value, parameters[name].get_val())
                    self.assertIs(parameters[name], method.get_form().get_field(name))
            method = add()
            method._raw_args.pargs = ['blue-mug', '3']
            parameters = method.parameters()
            self.assertEqual('blue-mug', parameters['product'].get_val())
            self.assertEqual('3', parameters['quantity'].get_val())
    def test_subtotal_uses_decimal(self):
        self.assertEqual(Decimal('0.30'), CartService.total([('0.10', 3)]))
        self.assertEqual(Decimal('0'), CartService.total([('1', 0)]))
        for lines in [[('NaN', 1)], [('-1', 1)], [('1', -1)]]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                CartService.total(lines)

    def test_signed_quantity_is_a_cli_positional_argument(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        parsed = ParseArgs()
        parsed.add_cli_line(['blue-mug', '-2'])
        self.assertEqual(['blue-mug', '-2'], parsed.pargs)
        method = add()
        method._raw_args.pargs = parsed.pargs
        with patch.object(Application, 'IS_HTTP', False):
            quantity = method.parameters()['quantity']
        self.assertEqual('-2', quantity.get_val())
        self.assertTrue(quantity.validate(quantity.get_val()))

    def test_cart_methods_are_private_and_authenticated(self):
        for cls in (add, cart, cart_pdf, remove):
            self.assertTrue(cls.gdo_needs_authentication(None))
            self.assertFalse(cls.gdo_in_channels(None))

    def test_http_add_requires_csrf_before_changing_cart(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        user = MagicMock()
        user.is_authenticated.return_value = True
        user.get_id.return_value = '42'
        for token, should_change in [('bad', False), ('valid', True)]:
            with self.subTest(token=token):
                method = add()
                method._env_user = user
                method.input('product', 'blue-mug').input('quantity', '2').input('csrf', token).input('submit', '1')
                method.err = MagicMock()
                method.reply = MagicMock()
                with patch.object(Application, 'IS_HTTP', True), \
                        patch.object(Application, 'current_href', return_value='/shop.add.html'), \
                        patch.object(Application, 'is_unit_test', return_value=False), \
                        patch.object(Application, 'is_html', return_value=True), \
                        patch.object(Application, 'status'), \
                        patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=user), \
                        patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']), \
                        patch('gdo.form.GDT_CSRF.Cache.set'), \
                        patch('gdo.shop.method.add.CartService.change') as change:
                    result = method.gdo_execute()
                if should_change:
                    change.assert_called_once_with('42', 'blue-mug', 2)
                    links = result.get_fields()[1].get_fields()
                    self.assertEqual(['/shop.cart.html?_lang=en', '/shop.products.html?_lang=en'],
                                     [link.render_href() for link in links])
                else:
                    change.assert_not_called()

    def test_add_failure_and_cli_success_do_not_return_links(self):
        Application.mode(Mode.render_cli)
        method = add()
        method._env_user = MagicMock()
        method.param_val = MagicMock(side_effect={'product': 'mug', 'quantity': '1'}.__getitem__)
        method.reply = MagicMock()
        method.err = MagicMock()
        with patch.object(Application, 'IS_HTTP', True), \
                patch('gdo.shop.method.add.CartService.change', side_effect=ValueError):
            self.assertIs(method.err.return_value, method.form_submitted())
            method.err.assert_called_once_with('shop_cart_change_failed')
            method.reply.assert_not_called()
        with patch.object(Application, 'IS_HTTP', False), patch('gdo.shop.method.add.CartService.change'):
            self.assertIs(method.reply.return_value, method.form_submitted())
            method.reply.assert_called_once_with('shop_cart_adjusted')

    def test_remove_requires_post_and_csrf_then_redirects_to_cart(self):
        Cache.init()
        Application.mode(Mode.render_html)
        user = MagicMock()
        user.is_authenticated.return_value = True
        user.get_id.return_value = '42'
        for verb, token, should_change in [('GET', 'valid', False), ('POST', 'bad', False), ('POST', 'valid', True)]:
            with self.subTest(verb=verb, token=token):
                method = remove()
                method._env_user = user
                method._raw_args.pargs = ['blue-mug']
                method.input('csrf', token).input('submit', '1')
                method.err = MagicMock()
                with (patch.object(Application, 'IS_HTTP', True),
                      patch.object(Application, 'get_request_method', return_value=verb),
                      patch.object(Application, 'current_href', return_value='/shop.remove.blue-mug.html'),
                      patch.object(Application, 'is_unit_test', return_value=False),
                      patch.object(Application, 'is_html', return_value=True),
                      patch.object(Application, 'status') as status, patch.object(Application, 'header') as header,
                      patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=user),
                      patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']),
                      patch('gdo.form.GDT_CSRF.Cache.set'), patch.object(CartService, 'change') as change,
                      Trans('en')):
                    method.gdo_execute()
                if should_change:
                    change.assert_called_once_with('42', 'blue-mug')
                    status.assert_called_once_with('303 See Other')
                    header.assert_called_once_with('Location', '/shop.cart.html?_lang=en')
                else:
                    change.assert_not_called()
                    header.assert_not_called()

    def test_unpublished_item_rolls_back(self):
        db = MagicMock()
        db.is_in_transaction.return_value = False
        products = MagicMock()
        product = products.select.return_value.where.return_value.for_update.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value
        product.gdo_val.return_value = '0'
        with patch('gdo.shop.CartService.Application.db', return_value=db), \
                patch('gdo.shop.CartService.GDO_ShopCart.table', return_value=MagicMock()), \
                patch('gdo.shop.CartService.GDO_ShopProduct.table', return_value=products):
            with self.assertRaises(ValueError):
                CartService.change(5, 'unpublished', 1)
        db.begin.assert_called_once()
        db.rollback.assert_called_once()
        db.commit.assert_not_called()

    def test_reject_invalid_input_before_database_access(self):
        with patch('gdo.shop.CartService.Application.db') as db:
            for owner, quantity in [(0, 1), (1, 0), (1, -1000001), (1, 1000001)]:
                with self.assertRaises(ValueError):
                    CartService.change(owner, 'item', quantity)
            db.assert_not_called()
