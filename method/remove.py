from gdo.shop.ShopParamForm import ShopParamForm
from gdo.core.GDT_String import GDT_String
from gdo.shop.CartService import CartService


class remove(ShopParamForm):
    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('product').maxlen(120).not_null().positional()]

    def form_submitted(self):
        try:
            CartService.change(self._env_user.get_id(), self.param_val('product'))
        except ValueError:
            return self.err('shop_cart_change_failed')
        return self.reply('shop_cart_removed')
