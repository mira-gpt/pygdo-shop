from gdo.base.util.href import href
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.ui.GDT_Link import GDT_Link


class coupons(MethodQueryTable):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopCoupon.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in
                ('coupon_id', 'coupon_code', 'coupon_enabled', 'coupon_starts', 'coupon_ends', 'coupon_limit')]

    def gdo_order_default(self):
        return 'coupon_id DESC'

    def render_coupon_code(self, _field, coupon):
        return (GDT_Link().href(href('shop', 'coupon_show', positional=(int(coupon.get_id()),)))
                .text_raw(coupon.gdo_val('coupon_code')).render_html())
