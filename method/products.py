from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.Util import html
from gdo.base.util.href import href
from gdo.core.GDT_String import GDT_String
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.message.GDT_HTML import GDT_HTML


class products(Method):
    """Browse published products enabled for the customer catalogue."""

    def gdo_parameters(self):
        return [GDT_String('search').maxlen(120).positional()]

    def gdo_execute(self):
        table = GDO_ShopProduct.table()
        query = table.select().where('product_published=1 AND product_catalogue=1')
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
            search_url = html(href('shop', 'search'))
            cart_url = html(href('shop', 'cart'))
            search = html(self.t('shop_search_products', ()))
            cart = html(self.t('shop_view_cart', ()))
            return GDT_HTML().html(f'<div class="shop-catalog"><div class="shop-grid">{content}</div>'
                                   f'<nav class="shop-catalog-actions"><a href="{search_url}">{search}</a>'
                                   f'<a href="{cart_url}">{cart}</a></nav></div>')
        return self.reply('%s', ('\n'.join(lines) if lines else self.t('shop_no_products', ()),))
