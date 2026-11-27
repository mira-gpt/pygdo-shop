from gdo.shop.ShopParamForm import ShopParamForm
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_Int import GDT_Int
from gdo.shop.CartService import CartService


class add(ShopParamForm):
    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('product').maxlen(120).not_null().positional(),
                GDT_Int('quantity').min(-1000000).max(1000000).initial('1').positional()]

    def form_submitted(self):
        try:
            CartService.change(self._env_user.get_id(), self.param_val('product'), int(self.param_val('quantity') or 1))
        except (ValueError, TypeError):
            return self.err('shop_cart_change_failed')
        return self.reply('shop_cart_adjusted')
