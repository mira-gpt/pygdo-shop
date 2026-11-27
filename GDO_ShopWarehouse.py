from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_String import GDT_String


class GDO_ShopWarehouse(GDO):
    def gdo_columns(self):
        return [GDT_AutoInc('warehouse_id'),
                GDT_String('warehouse_name').maxlen(255).not_null(),
                GDT_Bool('warehouse_active').not_null().initial('1')]

    def name_column(self):
        return self.table().column('warehouse_name')

    def render_name(self):
        return self.gdo_val('warehouse_name')
