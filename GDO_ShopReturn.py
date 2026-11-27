from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.core.GDT_User import GDT_User
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.date.GDT_Created import GDT_Created
from gdo.date.GDT_Timestamp import GDT_Timestamp
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem


class GDO_ShopReturn(GDO):
    def gdo_columns(self):
        return [GDT_AutoInc('return_id'),
                GDT_String('return_request').maxlen(64).ascii().case_s().not_null().unique(),
                GDT_Object('return_order').table(GDO_Order.table()).not_null(),
                GDT_Object('return_line').table(GDO_ShopOrderItem.table()).not_null(),
                GDT_UInt('return_quantity').min(1).not_null(),
                GDT_MoneyAmount('return_net').not_null(), GDT_MoneyAmount('return_tax').not_null(),
                GDT_String('return_state').maxlen(16).not_null().initial('pending'),
                GDT_String('return_refund_ref').ascii().case_s().maxlen(64),
                GDT_User('return_recorded_by'), GDT_Timestamp('return_recorded_at'),
                GDT_Created('return_created')]
