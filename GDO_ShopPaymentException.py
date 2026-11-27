from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.date.GDT_Created import GDT_Created
from gdo.payment.GDO_Order import GDO_Order


class GDO_ShopPaymentException(GDO):
    """A verified capture requiring manual resolution; never contains credentials."""

    def gdo_columns(self):
        return [GDT_String('spe_processor').maxlen(64).ascii().case_s().primary(),
                GDT_String('spe_capture').maxlen(64).ascii().case_s().primary(),
                GDT_Object('spe_order').table(GDO_Order.table()).not_null(),
                GDT_String('spe_reason').maxlen(64).not_null(),
                GDT_Created('spe_created')]
