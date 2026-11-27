from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount


class GDO_ShopCouponItem(GDO):
    def gdo_columns(self):
        return [GDT_Object('ci_coupon').table(GDO_ShopCoupon.table()).primary(),
                GDT_Object('ci_product').table(GDO_ShopProduct.table()).primary(),
                GDT_UInt('ci_quantity').min(1).not_null(),
                GDT_MoneyAmount('ci_unit_price').min(0).not_null()]
