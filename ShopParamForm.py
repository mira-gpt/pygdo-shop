from dataclasses import replace

from gdo.base.util.href import href
from gdo.core.GDT_ObjectSelect import GDT_ObjectSelect
from gdo.core.ObjectLookup import ObjectLookup
from gdo.form.MethodForm import MethodForm
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


_coupon = ObjectLookup(GDO_ShopCoupon, ('coupon_id', 'coupon_code'), ('coupon_code',))
_product = ObjectLookup(GDO_ShopProduct, ('product_id', 'product_name', 'product_slug'),
                        ('product_slug', 'product_name'))


class ShopParamForm(MethodForm):
    """Render declared method parameters on web forms as well as connectors."""

    object_lookups = {
        'coupon': replace(_coupon, link=(GDO_ShopCouponItem, 'ci_coupon', 'ci_product', _product)),
        'product': replace(_product, link=(GDO_ShopCouponItem, 'ci_product', 'ci_coupon', _coupon)),
        'package': _product,
    }

    def gdo_create_form(self, form):
        self.create_default_form_elements(form)
        # Method.parameters() normally initialized these from the route before
        # get_form() calls us. Reuse them so positional values are not lost
        # when MethodForm initializes its form fields again.
        fields = list(self._parameters.values()) if hasattr(self, '_parameters') else self.gdo_parameters()
        form.add_fields(*fields)
        # A positional URL preselects the object but would override a new POST selection.
        if any(isinstance(field, GDT_ObjectSelect) and field.has_completion() for field in fields):
            form.href(href('shop', self.get_name()))
