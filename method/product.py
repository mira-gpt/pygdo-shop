from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.Util import html
from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.net.GDT_Redirect import GDT_Redirect
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug
from gdo.message.GDT_HTML import GDT_HTML
from datetime import datetime, timezone
from gdo.shop.StockService import StockService


class product(Method):
    def gdo_render_title(self) -> str:
        name = getattr(self, '_product_title', None)
        return f'{html(name)} - Shop' if name else super().gdo_render_title()

    def gdo_parameters(self):
        return [GDT_String('slug').maxlen(120).not_null().positional()]

    def gdo_execute(self):
        self._product_title = None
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
        translations = item.translations()
        self._product_title = translations.get('product_name', item.gdo_val('product_name'))
        digital = item.gdo_val('product_needs_shipping') == '0'
        available = digital or StockService.has_available(item.get_id(), datetime.now(timezone.utc))
        digital_status = ('shop_digital_checkout' if digital and item.gdo_val('prod_after_paid')
                          else 'shop_digital_available')
        availability = self.t(digital_status if digital else
                              ('shop_available' if available else 'shop_unavailable'), ())
        if not Application.IS_HTTP:
            description = translations.get('product_description', item.gdo_val('product_description'))
            long_text = translations.get('product_long_description', item.gdo_val('product_long_description'))
            description = '\n\n'.join(filter(None, (description, long_text)))
            return self.reply('shop_product_detail', (self._product_title,
                              description, item.gdo_val('product_price'), availability))
        add_url = href('shop', 'add', positional=(item.gdo_val('product_slug'),)) if available else None
        card = item.render_card(detailed=True, availability=availability, add_url=add_url,
                                add_label=self.t('shop_add_to_cart', ()) if available else '',
                                translations=translations)
        browse = html(self.t('shop_browse_products', ()))
        cart = html(self.t('shop_view_cart', ()))
        return GDT_HTML().html(f'<div class="shop-catalog">{card}<nav class="shop-catalog-actions">'
                               f'<a href="{html(href("shop", "products"))}">{browse}</a>'
                               f'<a href="{html(href("shop", "cart"))}">{cart}</a></nav></div>')
