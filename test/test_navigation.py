from unittest.mock import MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.shop.method.manage import manage
from gdo.shop.method.orders import orders
from gdo.shop.method.staff_orders import staff_orders
from gdo.shop.method.returns import returns
from gdo.shop.method.payment_exceptions import payment_exceptions
from gdo.shop.method.warehouses import warehouses
from gdo.shop.method.coupons import coupons
from gdo.shop.method.coupon_show import coupon_show
from gdo.shop.method.order import order
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdotest.TestUtil import GDOTestCase


class ShopNavigationTest(GDOTestCase):
    def setUp(self):
        Application.mode(Mode.render_cli)

    def test_orders_require_private_authenticated_context(self):
        self.assertTrue(orders.gdo_needs_authentication(None))
        self.assertFalse(orders.gdo_in_channels(None))
        self.assertTrue(order.gdo_needs_authentication(None))
        self.assertFalse(order.gdo_in_channels(None))

    def test_order_detail_filters_owner_before_loading_snapshot(self):
        method = order()
        method._env_user = MagicMock()
        method._env_user.get_id.return_value = '123'
        method.param_val = MagicMock(return_value='9')
        method.err = MagicMock()
        table, checkout = MagicMock(), MagicMock()
        checkout.gdo_table_name.return_value = 'gdo_shop_checkout'
        table.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        with patch('gdo.shop.method.order.GDO_Order.table', return_value=table), \
                patch('gdo.shop.method.order.GDO_ShopCheckout.table', return_value=checkout):
            method.gdo_execute()
        table.select.return_value.where.assert_called_once_with(
            'order_id=9 AND order_user=123 AND order_id IN '
            '(SELECT checkout_order FROM gdo_shop_checkout WHERE checkout_owner=123)')
        method.err.assert_called_once_with('shop_order_unavailable')

    def test_order_detail_uses_saved_purchase_description(self):
        method = order()
        method._env_user = MagicMock()
        method._env_user.get_id.return_value = '123'
        method.param_val = MagicMock(return_value='9')
        method.reply = MagicMock()
        table, checkout, row = MagicMock(), MagicMock(), MagicMock()
        checkout.gdo_table_name.return_value = 'gdo_shop_checkout'
        table.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = row
        purchase = MagicMock(spec=GDO_ShopPurchase)
        purchase.gdo_payment_description.return_value = 'Mug × 2: 24.00 EUR'
        purchase.gdo_value.return_value = {'tax_context': {'shipping_address': 'Example 1', 'shipping_country': 'DE'}}
        row.get_item.return_value = purchase
        row.gdo_val.return_value = 'paid'
        with patch('gdo.shop.method.order.GDO_Order.table', return_value=table), \
                patch('gdo.shop.method.order.GDO_ShopCheckout.table', return_value=checkout), \
                patch('gdo.shop.method.order.PackingService.shipment_progress', return_value=(2, 3)):
            method.gdo_execute()
        method.reply.assert_called_once_with('%s', ('Order 9: paid\nMug × 2: 24.00 EUR\nDeliver to: Example 1 (DE)\nShipped: 2/3',))

    def test_operational_lists_are_staff_only_and_private(self):
        for method in (staff_orders, returns, payment_exceptions, warehouses, coupons, coupon_show):
            self.assertEqual('staff', method.gdo_user_permission(None))
            self.assertFalse(method.gdo_in_channels(None))

    def test_staff_orders_restricted_to_shop_checkout(self):
        table = MagicMock()
        checkout = MagicMock()
        checkout.gdo_table_name.return_value = 'gdo_shop_checkout'
        with patch('gdo.shop.method.staff_orders.GDO_Order.table', return_value=table), \
                patch('gdo.shop.method.staff_orders.GDO_ShopCheckout.table', return_value=checkout):
            staff_orders().gdo_table_query()
        table.select.return_value.where.assert_called_once_with(
            'order_id IN (SELECT checkout_order FROM gdo_shop_checkout)')

    def test_order_list_links_use_numeric_order_ids(self):
        row = MagicMock()
        row.get_id.return_value = '42'
        with patch('gdo.shop.method.orders.href', return_value='/detail') as detail_href:
            html = orders().render_order_id(None, row)
        self.assertIn('/detail', html)
        detail_href.assert_called_once_with('shop', 'order', positional=(42,))
        with patch('gdo.shop.method.staff_orders.href', return_value='/packing') as packing_href:
            html = staff_orders().render_order_id(None, row)
        self.assertIn('/packing', html)
        packing_href.assert_called_once_with('shop', 'packing', positional=(42,))

    def test_admin_lists_escape_names_and_link_to_correct_record(self):
        row = MagicMock()
        row.get_id.return_value = '42'
        row.gdo_val.return_value = '<script>bad</script>'
        with patch('gdo.shop.method.warehouses.href', return_value='/stock') as stock_href:
            html = warehouses().render_warehouse_name(None, row)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)
        stock_href.assert_called_once_with('shop', 'stock', positional=(42,))
        with patch('gdo.shop.method.warehouses.href', return_value='/warehouse') as warehouse_href:
            html = warehouses().render_warehouse_id(None, row)
        self.assertIn('/warehouse', html)
        warehouse_href.assert_called_once_with('shop', 'warehouse_crud', '&id=42')
        with patch('gdo.shop.method.coupons.href', return_value='/coupon') as coupon_href:
            html = coupons().render_coupon_code(None, row)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)
        coupon_href.assert_called_once_with('shop', 'coupon_show', positional=(42,))

    def test_manage_is_staff_only_and_escapes_product_name(self):
        self.assertEqual('staff', manage.gdo_user_permission(None))
        self.assertFalse(manage.gdo_in_channels(None))
        product = MagicMock()
        product.get_id.return_value = '7'
        product.gdo_val.side_effect = lambda name: {'product_name': '<script>bad</script>',
                                                   'product_slug': 'safe', 'product_price': '10'}[name]
        table = MagicMock()
        table.select.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.side_effect = [product, None]
        with patch('gdo.shop.method.manage.GDO_ShopProduct.table', return_value=table), \
                patch('gdo.shop.method.manage.href', return_value='/shop') as make_href:
            panel = manage().gdo_execute()
        text = panel.get_fields()[1].render_text(Mode.render_html)
        self.assertNotIn('<script>', text)
        self.assertIn('&lt;script&gt;', text)
        self.assertFalse(any(call.args[:2] == ('shop', 'rename_slug') for call in make_href.call_args_list))
