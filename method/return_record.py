import secrets

from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.ReturnService import ReturnService
from gdo.shop.ShopParamForm import ShopParamForm


class return_record(ShopParamForm):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_Object('order').table(GDO_Order.table()).not_null().positional(),
                GDT_Object('line').table(GDO_ShopOrderItem.table()).not_null().positional(),
                GDT_UInt('quantity').min(1).not_null().positional(),
                GDT_String('request_key').maxlen(64).not_null().initial(secrets.token_urlsafe(24))]

    def form_submitted(self):
        try:
            result = ReturnService.record(self.param_value('order').get_id(), self.param_value('line').get_id(),
                                          int(self.param_val('quantity')), self.param_val('request_key'))
        except ValueError:
            return self.err('shop_return_invalid')
        return self.reply('shop_return_recorded', (result.get_id(), result.gdo_val('return_net'),
                                                  result.gdo_val('return_tax')))
