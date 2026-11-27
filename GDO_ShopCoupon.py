from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt


class GDO_ShopCoupon(GDO):
    def gdo_columns(self):
        return [GDT_AutoInc('coupon_id'),
                GDT_String('coupon_code').maxlen(64).ascii().case_s().not_null().unique(),
                GDT_Bool('coupon_enabled').not_null().initial('0'),
                GDT_String('coupon_starts').maxlen(19).ascii(),
                GDT_String('coupon_ends').maxlen(19).ascii(),
                GDT_UInt('coupon_limit')]

    def name_column(self):
        return self.table().column('coupon_code')

    def render_name(self):
        return self.gdo_val('coupon_code')
