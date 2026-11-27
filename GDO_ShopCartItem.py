from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.core.GDT_User import GDT_User
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class GDO_ShopCartItem(GDO):
    def gdo_columns(self):
        return [
            GDT_User('item_owner').primary(),
            GDT_Object('item_product').table(GDO_ShopProduct.table()).primary(),
            GDT_UInt('item_quantity').min(0).not_null(),
        ]
