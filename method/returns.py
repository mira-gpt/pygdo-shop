from gdo.shop.GDO_ShopReturn import GDO_ShopReturn
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.base.util.href import href
from gdo.ui.GDT_Link import GDT_Link


class returns(MethodQueryTable):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopReturn.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in
                ('return_id', 'return_order', 'return_line', 'return_quantity',
                 'return_net', 'return_tax', 'return_state', 'return_refund_ref',
                 'return_recorded_by', 'return_recorded_at', 'return_created')]

    def render_return_id(self, _field, row):
        return_id = int(row.get_id())
        return (GDT_Link().href(href('shop', 'refund_record', positional=(return_id,)))
                .text_raw(str(return_id)).render_html())

    def gdo_order_default(self):
        return 'return_created DESC, return_id DESC'
