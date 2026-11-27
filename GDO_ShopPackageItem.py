from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage


class GDO_ShopPackageItem(GDO):
    def gdo_columns(self):
        return [GDT_Object('pi_package').table(GDO_ShopPackage.table()).primary(),
                GDT_Object('pi_order_item').table(GDO_ShopOrderItem.table()).primary(),
                GDT_UInt('pi_quantity').min(1).not_null()]
