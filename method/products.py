from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.Util import html
from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.CheckoutService import CheckoutService
from gdo.message.GDT_HTML import GDT_HTML


class products(Method):
    """Browse published products enabled for the customer catalogue."""

    def gdo_parameters(self):
        return [GDT_String('search').maxlen(120).positional()]

    def gdo_execute(self):
        user = getattr(self, '_env_user', None)
        closed = CheckoutService.public_shop_closed(user)
        table = GDO_ShopProduct.table()
        query = table.select().where('product_published=1 AND product_catalogue=1')
        if fixture := CheckoutService.hidden_sandbox_product(user):
            query.where(f'product_id<>{fixture}')
        term = (self.param_val('search', False) or '').strip()
        if term:
            quoted = table.quote(term)
            query.where(f'(LOCATE({quoted}, product_name)>0 OR LOCATE({quoted}, product_slug)>0)')
        result = query.order('product_name ASC, product_id ASC').nocache().exec()
        items = []
        while (item := result.fetch_object()) is not None:
            items.append(item)
        translations = GDO_ShopProduct.translations_for(items)
        lines = []
        cards = []
        for product in items:
            texts = translations.get(product.translation_object_key(), {})
            label = self.t('shop_product_row', (product.gdo_val('product_slug'),
                                                 texts.get('product_name', product.gdo_val('product_name')),
                                                 product.gdo_val('product_price')))
            lines.append(label)
            if Application.IS_HTTP:
                cards.append(product.render_card(translations=texts))
        if Application.IS_HTTP:
            content = ''.join(cards) if cards else f'<p>{html(self.t("shop_no_products", ()))}</p>'
            notice = ''
            cart_link = ''
            if closed:
                notice = f'<p class="shop-opening-notice" role="status">{html(self.t("shop_coming_soon", ()))}</p>'
            else:
                cart_link = f'<a href="{html(href("shop", "cart"))}">{html(self.t("shop_view_cart", ()))}</a>'
            if not closed and CheckoutService.checkout_environment(user) == 'sandbox':
                notice = f'<p role="status">{html(self.t("shop_sandbox_catalogue_notice", ()))}</p>'
            search_url = html(href('shop', 'search'))
            search = html(self.t('shop_search_products', ()))
            state = ' shop-preview' if closed else ''
            return GDT_HTML().html(f'<div class="shop-catalog{state}">{notice}<div class="shop-grid">{content}</div>'
                                   f'<nav class="shop-catalog-actions"><a href="{search_url}">{search}</a>'
                                   f'{cart_link}</nav></div>')
        return self.reply('%s', ('\n'.join(lines) if lines else self.t('shop_no_products', ()),))
