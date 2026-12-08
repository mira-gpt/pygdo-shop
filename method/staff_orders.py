from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.base.util.href import href
from gdo.ui.GDT_Link import GDT_Link


class staff_orders(MethodQueryTable):
    """Staff view restricted to orders created by shop checkout."""

    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_Order.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in
                ('order_id', 'order_user', 'order_title', 'order_created', 'order_price', 'order_status')]

    def gdo_table_query(self):
        checkout = GDO_ShopCheckout.table().gdo_table_name()
        return self.gdo_table().select().where(
            f"order_environment='live' AND order_id IN (SELECT checkout_order FROM {checkout})")

    def gdo_order_default(self):
        return 'order_created DESC, order_id DESC'

    def render_order_id(self, _field, order):
        order_id = int(order.get_id())
        return GDT_Link().href(href('shop', 'packing', positional=(order_id,))).text_raw(str(order_id)).render_html()
