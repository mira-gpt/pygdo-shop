from gdo.base.Application import Application
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.shop.ShopParamForm import ShopParamForm
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_Int import GDT_Int
from gdo.shop.CartService import CartService
from gdo.shop.CheckoutService import CheckoutService
from gdo.ui.GDT_Link import GDT_Link


class add(ShopParamForm):
    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('product').label('shop_add_product').maxlen(120).not_null().positional(),
                GDT_Int('quantity').label('shop_add_quantity').min(-1000000).max(1000000).initial('1').positional()]

    def gdo_submit_button(self):
        return super().gdo_submit_button().text('shop_add_to_cart')

    def gdo_execute(self):
        if CheckoutService.public_shop_closed(self._env_user):
            return self.reply('shop_coming_soon')
        return super().gdo_execute()

    def form_submitted(self):
        if CheckoutService.public_shop_closed(self._env_user):
            return self.err('shop_coming_soon')
        try:
            CartService.change(self._env_user.get_id(), self.param_val('product'), int(self.param_val('quantity') or 1))
        except (ValueError, TypeError):
            return self.err('shop_cart_change_failed')
        message = self.reply('shop_cart_adjusted')
        if not Application.IS_HTTP:
            return message
        return GDT_Container().vertical().add_fields(
            message,
            GDT_Container().add_class('shop-catalog-actions').add_fields(
                GDT_Link().href(href('shop', 'cart')).text('shop_view_cart'),
                GDT_Link().href(href('shop', 'products')).text('shop_browse_products'),
            ),
        )
