from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.date.GDT_Timestamp import GDT_Timestamp
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class GDO_ShopReservation(GDO):
    def gdo_columns(self):
        return [GDT_Object('reservation_order').table(GDO_Order.table()).primary(),
                GDT_Object('reservation_product').table(GDO_ShopProduct.table()).primary(),
                GDT_Object('reservation_warehouse').table(GDO_ShopWarehouse.table()).not_null(),
                GDT_UInt('reservation_quantity').min(1).not_null(),
                GDT_String('reservation_state').maxlen(16).not_null().initial('held'),
                GDT_Timestamp('reservation_expires').not_null()]
