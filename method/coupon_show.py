from gdo.base.Application import Application
from gdo.base.Method import Method
from gdo.base.util.href import href
from gdo.base.Util import html
from gdo.message.GDT_HTML import GDT_HTML
from gdo.core.GDT_Object import GDT_Object
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.shop.GDO_ShopProduct import display_price


class coupon_show(Method):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_Object('coupon').table(GDO_ShopCoupon.table()).not_null().positional()]

    def gdo_execute(self):
        coupon = self.param_value('coupon')
        coupon_id = int(coupon.get_id())
        effects = (GDO_ShopCouponEffect.table().select().where(f'effect_coupon={coupon_id}')
                   .order('effect_position ASC, effect_id ASC').nocache().exec())
        query = GDO_ShopCouponItem.table().select().where(f'ci_coupon={coupon_id}')
        if Application.IS_HTTP:
            query.join_object('ci_product', 'LEFT JOIN').only_select('ci_product, ci_quantity, ci_unit_price, product_name')
        items = query.order('ci_product ASC').nocache().exec()
        effects, items = list(effects), list(items)
        if Application.IS_HTTP:
            return self.card(coupon, coupon_id, effects, items)
        lines = [self.t('shop_coupon_summary', (coupon.gdo_val('coupon_code'),))]
        for effect in effects:
            lines.append(self.t('shop_coupon_effect_row', (effect.gdo_val('effect_id'),
                         effect.gdo_val('effect_position'), effect.gdo_val('effect_type'), effect.gdo_val('effect_value'))))
        for item in items:
            lines.append(self.t('shop_coupon_item_row', (item.gdo_val('ci_product'),
                         item.gdo_val('ci_quantity'), item.gdo_val('ci_unit_price'))))
        return self.reply('%s', ('\n'.join(lines),))

    def card(self, coupon, coupon_id, effects, items):
        def label(key, *args):
            return html(self.t(key, args))

        def remove(kind, entry_id):
            url = href('shop', 'coupon_entry_remove', positional=(coupon_id, kind, entry_id))
            return (f'<a class="shop-coupon-remove" href="{html(url)}" '
                    f'aria-label="{label("shop_remove_coupon_" + kind, entry_id)}">'
                    f'{label("shop_coupon_remove")}</a>')

        enabled = coupon.gdo_val('coupon_enabled') == '1'
        state = 'enabled' if enabled else 'disabled'
        code = html(coupon.gdo_val('coupon_code'))
        edit = html(href('shop', 'coupon_crud', f'&id={coupon_id}'))
        reward = html(href('shop', 'coupon_item_set', positional=(coupon_id,)))
        effect = html(href('shop', 'coupon_effect_set', positional=(coupon_id,)))
        parts = [
            '<article class="shop-card shop-coupon">',
            f'<header><div><small>{label("mt_shop_coupon_show")} #{coupon_id}</small>'
            f'<h1>{code}</h1></div><span class="shop-coupon-{state}">{label("shop_coupon_" + state)}</span></header>',
            '<dl>',
        ]
        for key in ('coupon_limit', 'coupon_starts', 'coupon_ends'):
            value = coupon.gdo_val(key)
            if value not in (None, '') or key == 'coupon_limit':
                text = html(str(value)) if value not in (None, '') else label('shop_coupon_unlimited')
                parts.append(f'<div><dt>{label("shop_" + key)}</dt><dd>{text}</dd></div>')
        parts.append('</dl>')
        if items:
            parts.append(f'<h2>{label("shop_coupon_rewards")}</h2>')
        for item in items:
            product = int(item.gdo_val('ci_product'))
            name = html(item.gdo_val('product_name') or '')
            quantity = int(item.gdo_val('ci_quantity'))
            price = display_price(item.gdo_val('ci_unit_price'))
            cost = label('shop_coupon_free') if price == '0.00' else label('shop_coupon_each', price)
            parts.append(f'<div class="shop-coupon-row"><strong>{quantity} × {name} <small>#{product}</small></strong>'
                         f'<b>{cost}</b>{remove("reward", product)}</div>')
        if effects:
            parts.append(f'<h2>{label("shop_coupon_effects")}</h2>')
        for row in effects:
            position = int(row.gdo_val('effect_position'))
            amount = display_price(row.gdo_val('effect_value'))
            unit = '%' if row.gdo_val('effect_type') == 'percent' else ' EUR'
            parts.append(f'<div class="shop-coupon-row"><strong>{label("shop_coupon_position", position)}</strong>'
                         f'<b>−{amount}{unit}</b>{remove("effect", int(row.gdo_val("effect_id")))}</div>')
        if not items and not effects:
            parts.append(f'<p>{label("shop_coupon_empty")}</p>')
        parts.extend([
            '<footer class="shop-cart-actions">',
            f'<a class="shop-cart-primary" href="{reward}">{label("shop_manage_coupon_items")}</a>',
            f'<a href="{effect}">{label("shop_manage_coupon_effects")}</a>',
            f'<a href="{edit}">{label("shop_edit_coupon")}</a>',
            '</footer></article>',
        ])
        return GDT_HTML().html(''.join(parts))
