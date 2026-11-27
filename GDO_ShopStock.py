from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class GDO_ShopStock(GDO):
    def gdo_columns(self):
        return [GDT_Object('stock_warehouse').table(GDO_ShopWarehouse.table()).primary(),
                GDT_Object('stock_product').table(GDO_ShopProduct.table()).primary(),
                GDT_UInt('stock_on_hand').not_null().initial('0')]
