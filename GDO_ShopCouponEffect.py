from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon


class GDO_ShopCouponEffect(GDO):
    def gdo_columns(self):
        return [GDT_AutoInc('effect_id'),
                GDT_Object('effect_coupon').table(GDO_ShopCoupon.table()).not_null(),
                GDT_UInt('effect_position').not_null(),
                GDT_String('effect_type').maxlen(16).not_null(),
                GDT_MoneyAmount('effect_value').not_null().min(0)]
