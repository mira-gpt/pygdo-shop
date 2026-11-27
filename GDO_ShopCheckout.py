from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_User import GDT_User
from gdo.payment.GDO_Order import GDO_Order


class GDO_ShopCheckout(GDO):
    def gdo_columns(self):
        return [GDT_User('checkout_owner').primary(),
                GDT_String('checkout_key').maxlen(64).ascii().case_s().primary(),
                GDT_String('checkout_fingerprint').maxlen(64).ascii().case_s().not_null(),
                GDT_Object('checkout_order').table(GDO_Order.table()).not_null()]
