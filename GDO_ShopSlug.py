from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class GDO_ShopSlug(GDO):
    def gdo_columns(self):
        return [GDT_String('slug_name').maxlen(120).ascii().case_s().primary(),
                GDT_Object('slug_product').table(GDO_ShopProduct.table()).not_null()]
