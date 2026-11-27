from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.date.GDT_Timestamp import GDT_Timestamp
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon


class GDO_ShopCouponUse(GDO):
    def gdo_columns(self):
        return [GDT_Object('cu_order').table(GDO_Order.table()).primary(),
                GDT_Object('cu_coupon').table(GDO_ShopCoupon.table()).not_null(),
                GDT_String('cu_state').maxlen(16).not_null().initial('held'),
                GDT_Timestamp('cu_expires').not_null()]
