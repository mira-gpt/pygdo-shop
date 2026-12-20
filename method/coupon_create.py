import re
from decimal import Decimal

from gdo.base.Util import module_enabled
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.CouponCommand import CouponCommand
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon


class coupon_create(CouponCommand):
    @classmethod
    def gdo_trigger(cls):
        return 'coupon.create'

    def gdo_user_permission(self):
        return 'owner'

    def gdo_parameters(self):
        return super().gdo_parameters() + [GDT_String('reward').maxlen(24).not_null().positional(),
                                           GDT_UInt('limit').min(1).initial('1').not_null()]

    def apply(self, user, code):
        limit = int(self.param_val('limit'))
        values = CouponAdminService.validate_coupon({'coupon_code': code, 'coupon_enabled': '1',
                                                      'coupon_limit': str(limit)})
        reward = self.param_val('reward')
        if limit < 1:
            raise ValueError('Invalid limit')
        if re.fullmatch(r'[0-9]+credits', reward) and module_enabled('payment_credits'):
            from gdo.payment_credits.GDO_CreditsCoupon import GDO_CreditsCoupon
            GDO_CreditsCoupon.issue(user, code, int(reward[:-7]), limit)
        elif re.fullmatch(r'[0-9]+(?:\.[0-9]{1,2})?%', reward):
            percent = Decimal(reward[:-1])
            if not 0 < percent <= 100 or GDO_ShopCoupon.table().get_by('coupon_code', code):
                raise ValueError('Invalid or duplicate discount')
            coupon = GDO_ShopCoupon.blank(values).insert()
            CouponAdminService.set_effect(coupon.get_id(), 1, 'percent', percent)
        else:
            raise ValueError('Invalid reward')
        return self.reply('shop_coupon_created', (reward, limit))
