from decimal import Decimal
from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.shop.CartService import CartService
from gdo.shop.method.add import add
from gdo.shop.method.cart import cart
from gdo.shop.method.remove import remove
from gdo.shop.method.search import search
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.base.ParseArgs import ParseArgs


class CartTest(GDOTestCase):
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
        for cls in (add, cart, remove):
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
                    method.gdo_execute()
                if should_change:
                    change.assert_called_once_with('42', 'blue-mug', 2)
                else:
                    change.assert_not_called()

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
