from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.Trans import sitename
from gdo.base.Util import html
from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.net.GDT_Redirect import GDT_Redirect
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct, display_price
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug
from gdo.message.GDT_HTML import GDT_HTML
from datetime import datetime, timezone
from gdo.shop.StockService import StockService
from gdo.shop.CheckoutService import CheckoutService


class product(Method):
    DESCRIPTION_LIMIT = 192

    def gdo_render_title(self) -> str:
        name = getattr(self, '_product_title', None)
        return html(name) if name else super().gdo_render_title()

    def gdo_render_descr(self) -> str:
        description = getattr(self, '_product_meta_description', None)
        return html(description) if description else super().gdo_render_descr()

    @classmethod
    def description_excerpt(cls, text: str | None) -> str:
        text = ' '.join((text or '').split())
        if len(text) <= cls.DESCRIPTION_LIMIT:
            return text
        prefix = text[:cls.DESCRIPTION_LIMIT - 1]
        if text[len(prefix)] != ' ' and not prefix.endswith(' '):
            prefix = prefix.rpartition(' ')[0] or prefix
        return prefix.rstrip() + '…'

    def gdo_parameters(self):
        return [GDT_String('slug').maxlen(120).not_null().positional()]

    def gdo_execute(self):
        self._product_title = None
        self._product_meta_description = None
        table = GDO_ShopProduct.table()
        fixture = CheckoutService.hidden_sandbox_product(getattr(self, '_env_user', None))
        visibility = f' AND product_id<>{fixture}' if fixture else ''
        slug = table.quote(self.param_val('slug'))
        item = (table.select().where(f'product_slug={slug} AND product_published=1 '
                                    'AND product_catalogue=1' + visibility).first().nocache().exec().fetch_object())
        if item is None:
            aliases = GDO_ShopSlug.table()
            alias = (aliases.select().where(f'slug_name={slug}').first().nocache().exec().fetch_object())
            if alias is None:
                return self.err('shop_product_not_found')
            product_id = int(alias.gdo_val('slug_product'))
            item = (table.select().where(f'product_id={product_id} AND product_published=1 '
                                         'AND product_catalogue=1' + visibility).first().nocache().exec().fetch_object())
            if item is None:
                return self.err('shop_product_not_found')
            if Application.IS_HTTP:
                return GDT_Redirect().href(href('shop', 'product', positional=(item.gdo_val('product_slug'),)))
            self.msg('shop_slug_current', (item.gdo_val('product_slug'),))
        translations = item.translations()
        closed = CheckoutService.public_shop_closed(getattr(self, '_env_user', None))
        self._product_title = translations.get('product_name', item.gdo_val('product_name'))
        description = translations.get('product_description', item.gdo_val('product_description'))
        long_text = translations.get('product_long_description', item.gdo_val('product_long_description'))
        digital = item.gdo_val('product_needs_shipping') == '0'
        available = not closed and (digital or StockService.has_available(item.get_id(), datetime.now(timezone.utc)))
        digital_status = ('shop_digital_checkout' if digital and item.gdo_val('prod_after_paid')
                          else 'shop_digital_available')
        availability = self.t('shop_coming_soon' if closed else digital_status if digital else
                              ('shop_available' if available else 'shop_unavailable'), ())
        if not Application.IS_HTTP:
            description = '\n\n'.join(filter(None, (description, long_text)))
            return self.reply('shop_product_detail', (self._product_title,
                              description, item.gdo_val('product_price'), availability))
        excerpt = self.description_excerpt(long_text) or self.description_excerpt(description)
        price = f"{display_price(item.gdo_val('product_price'))} EUR"
        self._product_meta_description = ' - '.join(filter(None, (price, f'{sitename()} Shop', excerpt)))
        add_url = href('shop', 'add', positional=(item.gdo_val('product_slug'),)) if available else None
        card = item.render_card(detailed=True, availability=availability, add_url=add_url,
                                add_label=self.t('shop_add_to_cart', ()) if available else '',
                                translations=translations)
        browse = html(self.t('shop_browse_products', ()))
        cart_link = ('' if closed else
                     f'<a href="{html(href("shop", "cart"))}">{html(self.t("shop_view_cart", ()))}</a>')
        state = ' shop-preview' if closed else ''
        return GDT_HTML().html(f'<div class="shop-catalog{state}">{card}<nav class="shop-catalog-actions">'
                               f'<a href="{html(href("shop", "products"))}">{browse}</a>'
                               f'{cart_link}</nav></div>')
