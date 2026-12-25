from gdo.core.GDT_Enum import GDT_Enum
from gdo.core.GDT_ObjectSelect import GDT_ObjectSelect
from gdo.core.GDT_UInt import GDT_UInt
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.shop.ShopParamForm import ShopParamForm
from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon


class coupon_effect_set(ShopParamForm):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_ObjectSelect('coupon').table(GDO_ShopCoupon.table()).autocomplete().not_null().positional(),
                GDT_UInt('position').not_null().positional(),
                GDT_Enum('kind').choices({'percent': 'percent', 'fixed': 'fixed'}).not_null().positional(),
                GDT_MoneyAmount('value').min(0).not_null().positional()]

    def form_submitted(self):
        try:
            CouponAdminService.set_effect(self.param_value('coupon').get_id(), int(self.param_val('position')),
                                          self.param_val('kind'), self.param_val('value'))
        except ValueError:
            return self.err('shop_coupon_admin_invalid')
        return self.reply('shop_coupon_admin_updated')
