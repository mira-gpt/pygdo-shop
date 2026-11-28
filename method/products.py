from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.core.GDT_String import GDT_String
from gdo.ui.GDT_Link import GDT_Link
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.ProductImage import product_image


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
        lines = []
        panel = GDT_Container().vertical() if Application.IS_HTTP else None
        while (product := result.fetch_object()) is not None:
            label = self.t('shop_product_row', (product.gdo_val('product_slug'),
                                                 product.gdo_val('product_name'),
                                                 product.gdo_val('product_price')))
            lines.append(label)
            if panel is not None:
                if image := product_image(product):
                    panel.add_field(image)
                panel.add_field(GDT_Link().href(href('shop', 'product', positional=(product.gdo_val('product_slug'),)))
                                .text_raw(label))
        if panel is not None:
            if not lines:
                panel.add_field(self.reply('shop_no_products'))
            panel.add_field(GDT_Link().href(href('shop', 'search')).text('shop_search_products'))
            panel.add_field(GDT_Link().href(href('shop', 'cart')).text('shop_view_cart'))
            return panel
        return self.reply('%s', ('\n'.join(lines) if lines else self.t('shop_no_products', ()),))
