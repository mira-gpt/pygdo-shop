from gdo.base.Method import Method
from gdo.base.Application import Application
from gdo.base.util.href import href
from gdo.base.Util import html
from gdo.form.GDT_CSRF import GDT_CSRF
from gdo.message.GDT_HTML import GDT_HTML
from gdo.shop.CartService import CartService
from gdo.shop.CheckoutService import CheckoutService
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct, display_price


class cart(Method):
    def gdo_render_title(self) -> str:
        title = super().gdo_render_title()
        count = getattr(self, '_line_item_count', None)
        return title if count is None else f'{title} ({count})'

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def cart_entries(self):
        owner = int(self._env_user.get_id())
        rows = (GDO_ShopCartItem.table().select().where(f'item_owner={owner}')
                .order('item_product ASC').nocache().exec())
        while (row := rows.fetch_object()) is not None:
            product_id = row.gdo_val('item_product')
            product = GDO_ShopProduct.table().get_by_id(product_id)
            slug = product.gdo_val('product_slug') if product is not None else None
            if product is None or product.gdo_val('product_published') != '1' or product.gdo_val('product_catalogue') != '1':
                yield self.t('shop_cart_unavailable', (product_id,)), slug, None, None
                continue
            yield (product.gdo_val('product_name'), slug, int(row.gdo_val('item_quantity')),
                   product.gdo_val('product_price'))

    def gdo_execute(self):
        if CheckoutService.public_shop_closed(self._env_user):
            return self.reply('shop_coming_soon')
        entries = list(self.cart_entries())
        self._line_item_count = len(entries)
        if Application.IS_HTTP:
            Application.header('Cache-Control', 'private, no-store')
            return GDT_HTML().html(self.cart_html(entries))
        lines, amounts = [], []
        for name, _slug, quantity, price in entries:
            if price is None:
                lines.append(name)
            else:
                lines.append(self.t('shop_cart_row', (name, quantity, price)))
                amounts.append((price, quantity))
        if lines:
            lines.append(self.t('shop_cart_subtotal', (str(CartService.total(amounts)),)))
        return self.reply('%s', ('\n'.join(lines) if lines else self.t('shop_cart_empty', ()),))

    def cart_html(self, entries, *, printable=False):
        def label(key, *args):
            return html(self.t(key, args))

        def money(amount):
            value = display_price(amount)
            if Application.get_lang_iso() == 'de':
                value = value.replace('.', ',')
            return f'{value} EUR'

        markup = ['<section class="shop-cart">', f'<h1>{label("mt_shop_cart")}</h1>']
        if entries:
            columns = ['product_name', 'shop_add_quantity', 'shop_cart_unit_price', 'shop_cart_line_total']
            if not printable:
                columns.append('shop_cart_actions')
            markup.append('<div class="shop-cart-table"><table><thead><tr>')
            markup.extend(f'<th scope="col">{label(key)}</th>' for key in columns)
            markup.append('</tr></thead><tbody>')
            amounts = []
            csrf = None
            for name, slug, quantity, price in entries:
                markup.append(f'<tr><th scope="row">{html(name)}</th>')
                if price is None:
                    markup.append('<td>—</td><td>—</td><td>—</td>')
                else:
                    amounts.append((price, quantity))
                    markup.append(f'<td>{quantity}</td><td>{money(price)}</td>'
                                  f'<td>{money(CartService.total([(price, quantity)]))}</td>')
                if not printable:
                    if slug:
                        if csrf is None:
                            csrf = GDT_CSRF().render_form()
                        url = html(href('shop', 'remove', positional=(slug,)))
                        markup.append(f'<td><form method="post" action="{url}">{csrf}'
                                      f'<button type="submit" name="submit" value="1" '
                                      f'aria-label="{label("shop_remove_product", name)}">'
                                      f'{label("shop_cart_remove")}</button></form></td>')
                    else:
                        markup.append('<td>—</td>')
                markup.append('</tr>')
            markup.append('</tbody></table></div>')
            markup.append(f'<div class="shop-cart-summary"><strong>{label("shop_cart_subtotal_label")}'
                          f' <span>{money(CartService.total(amounts))}</span></strong>'
                          f'<p>{label("shop_cart_subtotal_note")}</p></div>')
        else:
            markup.append(f'<p>{label("shop_cart_empty")}</p>')
        if not printable:
            markup.append('<nav class="shop-cart-actions">')
            if entries:
                markup.append(f'<a class="shop-cart-primary" href="{html(href("shop", "checkout"))}">'
                              f'{label("shop_checkout_link")}</a>')
                markup.append(f'<a href="{html(href("shop", "cart_pdf"))}">{label("mt_shop_cart_pdf")}</a>')
            else:
                markup.append(f'<a href="{html(href("shop", "checkout"))}">{label("shop_gift_checkout")}</a>')
            markup.append(f'<a href="{html(href("shop", "products"))}">{label("shop_browse_products")}</a></nav>')
        markup.append('</section>')
        return ''.join(markup)
