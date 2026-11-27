from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.net.GDT_Redirect import GDT_Redirect
from gdo.shop.ShopParamForm import ShopParamForm


class search(ShopParamForm):
    """Search is navigation only; it does not modify the cart."""

    def gdo_needs_authentication(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('search').maxlen(120).not_null().positional()]

    def form_submitted(self):
        term = (self.param_val('search') or '').strip()
        if not term:
            return self.err('shop_search_empty')
        return GDT_Redirect().href(href('shop', 'products', positional=(term,)))
