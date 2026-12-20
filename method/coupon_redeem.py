from gdo.base.Util import module_enabled
from gdo.shop.CouponCommand import CouponCommand


class coupon_redeem(CouponCommand):
    @classmethod
    def gdo_trigger(cls):
        return 'coupon.redeem'

    def gdo_user_type(self):
        return 'member'

    def apply(self, user, code):
        if not module_enabled('payment_credits'):
            raise ValueError('Credits unavailable')
        from gdo.payment_credits.GDO_CreditsCoupon import GDO_CreditsCoupon
        return self.reply('shop_coupon_redeemed', (GDO_CreditsCoupon.redeem(user, code),))
