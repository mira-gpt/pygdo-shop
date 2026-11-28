from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.net.GDT_Redirect import GDT_Redirect
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug
from gdo.core.GDT_Container import GDT_Container
from gdo.ui.GDT_Link import GDT_Link
from datetime import datetime, timezone
from gdo.shop.StockService import StockService
from gdo.shop.ProductImage import product_image


class product(Method):
    def gdo_parameters(self):
        return [GDT_String('slug').maxlen(120).not_null().positional()]

    def gdo_execute(self):
        table = GDO_ShopProduct.table()
        slug = table.quote(self.param_val('slug'))
        item = (table.select().where(f'product_slug={slug} AND product_published=1 '
                                    'AND product_catalogue=1').first().nocache().exec().fetch_object())
        if item is None:
            aliases = GDO_ShopSlug.table()
            alias = (aliases.select().where(f'slug_name={slug}').first().nocache().exec().fetch_object())
            if alias is None:
                return self.err('shop_product_not_found')
            product_id = int(alias.gdo_val('slug_product'))
            item = (table.select().where(f'product_id={product_id} AND product_published=1 '
                                         'AND product_catalogue=1').first().nocache().exec().fetch_object())
            if item is None:
                return self.err('shop_product_not_found')
            if Application.IS_HTTP:
                return GDT_Redirect().href(href('shop', 'product', positional=(item.gdo_val('product_slug'),)))
            self.msg('shop_slug_current', (item.gdo_val('product_slug'),))
        available = (item.gdo_val('product_needs_shipping') == '1' and
                     StockService.has_available(item.get_id(), datetime.now(timezone.utc)))
        availability = self.t('shop_available' if available else 'shop_unavailable', ())
        detail = self.reply('shop_product_detail', (item.gdo_val('product_name'),
                            item.gdo_val('product_description') or '', item.gdo_val('product_price'), availability))
        if not Application.IS_HTTP:
            return detail
        panel = GDT_Container().vertical()
        if image := product_image(item, '320'):
            panel.add_field(image)
        panel.add_field(detail)
        if available:
            panel.add_field(GDT_Link().href(href('shop', 'add', positional=(item.gdo_val('product_slug'),)))
                            .text('shop_add_to_cart'))
        return panel.add_fields(GDT_Link().href(href('shop', 'products')).text('shop_browse_products'),
                                GDT_Link().href(href('shop', 'cart')).text('shop_view_cart'))
