from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.ui.GDT_Link import GDT_Link
from gdo.shop.CartService import CartService
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class cart(Method):
    def gdo_render_title(self) -> str:
        title = super().gdo_render_title()
        count = getattr(self, '_line_item_count', None)
        return title if count is None else f'{title} ({count})'

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_execute(self):
        self._line_item_count = None
        owner = int(self._env_user.get_id())
        rows = (GDO_ShopCartItem.table().select().where(f'item_owner={owner}')
                .order('item_product ASC').nocache().exec())
        lines, amounts, remove_slugs = [], [], []
        while (row := rows.fetch_object()) is not None:
            product = GDO_ShopProduct.table().get_by_id(row.gdo_val('item_product'))
            if product is None or product.gdo_val('product_published') != '1' or product.gdo_val('product_catalogue') != '1':
                lines.append(self.t('shop_cart_unavailable', (row.gdo_val('item_product'),)))
                if product is not None:
                    remove_slugs.append((product.gdo_val('product_slug'), product.gdo_val('product_name')))
                continue
            quantity = int(row.gdo_val('item_quantity'))
            remove_slugs.append((product.gdo_val('product_slug'), product.gdo_val('product_name')))
            amounts.append((product.gdo_val('product_price'), quantity))
            lines.append(self.t('shop_cart_row', (product.gdo_val('product_name'), quantity,
                                                   product.gdo_val('product_price'))))
        self._line_item_count = len(lines)
        if lines:
            lines.append(self.t('shop_cart_subtotal', (str(CartService.total(amounts)),)))
        detail = self.reply('%s', ('\n'.join(lines) if lines else self.t('shop_cart_empty', ()),))
        if not Application.IS_HTTP:
            return detail
        panel = GDT_Container().vertical().add_field(detail)
        for slug, name in remove_slugs:
            panel.add_field(GDT_Link().href(href('shop', 'remove', positional=(slug,)))
                            .text_raw(self.t('shop_remove_product', (name,))))
        if lines:
            panel.add_field(GDT_Link().href(href('shop', 'checkout')).text('shop_checkout_link'))
        panel.add_field(GDT_Link().href(href('shop', 'products')).text('shop_browse_products'))
        return panel
