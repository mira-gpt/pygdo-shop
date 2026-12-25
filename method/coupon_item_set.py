from gdo.core.GDT_ObjectSelect import GDT_ObjectSelect
from gdo.core.GDT_UInt import GDT_UInt
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.shop.ShopParamForm import ShopParamForm
from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class coupon_item_set(ShopParamForm):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_ObjectSelect('coupon').table(GDO_ShopCoupon.table()).autocomplete().not_null().positional(),
                GDT_ObjectSelect('product').table(GDO_ShopProduct.table()).autocomplete().not_null().positional(),
                GDT_UInt('quantity').min(1).not_null().positional(),
                GDT_MoneyAmount('unit_price').min(0).not_null().positional()]

    def form_submitted(self):
        try:
            CouponAdminService.set_reward(self.param_value('coupon').get_id(), self.param_value('product').get_id(),
                                          int(self.param_val('quantity')), self.param_val('unit_price'))
        except ValueError:
            return self.err('shop_coupon_admin_invalid')
        return self.reply('shop_coupon_admin_updated')
