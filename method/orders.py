from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.base.util.href import href
from gdo.ui.GDT_Link import GDT_Link


class orders(MethodQueryTable):
    """Show only the current customer's shop orders."""

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_Order.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in
                ('order_id', 'order_title', 'order_created', 'order_price', 'order_environment', 'order_status')]

    def gdo_table_query(self):
        owner = int(self._env_user.get_id())
        if owner <= 0:
            raise ValueError('Invalid order owner')
        checkout_table = GDO_ShopCheckout.table().gdo_table_name()
        return self.gdo_table().select().where(
            f'order_user={owner} AND order_id IN (SELECT checkout_order FROM {checkout_table} '
            f'WHERE checkout_owner={owner})')

    def gdo_order_default(self):
        return 'order_created DESC, order_id DESC'

    def render_order_id(self, _field, order):
        order_id = int(order.get_id())
        return GDT_Link().href(href('shop', 'order', positional=(order_id,))).text_raw(str(order_id)).render_html()
