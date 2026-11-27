from gdo.base.util.href import href
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.ui.GDT_Link import GDT_Link


class warehouses(MethodQueryTable):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopWarehouse.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in ('warehouse_id', 'warehouse_name', 'warehouse_active')]

    def gdo_order_default(self):
        return 'warehouse_name ASC, warehouse_id ASC'

    def render_warehouse_name(self, _field, warehouse):
        return (GDT_Link().href(href('shop', 'stock', positional=(int(warehouse.get_id()),)))
                .text_raw(warehouse.gdo_val('warehouse_name')).render_html())

    def render_warehouse_id(self, _field, warehouse):
        warehouse_id = int(warehouse.get_id())
        return (GDT_Link().href(href('shop', 'warehouse_crud', f'&id={warehouse_id}'))
                .text_raw(str(warehouse_id)).render_html())
