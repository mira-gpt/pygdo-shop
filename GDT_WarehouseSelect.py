from gdo.core.GDT_Select import GDT_Select
from gdo.base.Util import html
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class GDT_WarehouseSelect(GDT_Select):
    """Choose an active warehouse by its exact numeric ID."""

    def gdo_choices(self):
        result = (GDO_ShopWarehouse.table().select().where('warehouse_active=1')
                  .order('warehouse_name ASC, warehouse_id ASC').nocache().exec())
        choices = {}
        while (warehouse := result.fetch_object()) is not None:
            # GDT_Select's HTML template inserts option labels as markup.
            choices[str(warehouse.get_id())] = html(warehouse.gdo_val('warehouse_name'))
        return choices

    def validate(self, val):
        if val is not None and val not in self.init_choices():
            return self.error_invalid_choice()
        return super().validate(val)
