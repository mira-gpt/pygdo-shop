from gdo.base.Application import Application
from gdo.base.Method import Method
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.core.GDT_Object import GDT_Object
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.ui.GDT_Link import GDT_Link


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
        items = (GDO_ShopCouponItem.table().select().where(f'ci_coupon={coupon_id}')
                 .order('ci_product ASC').nocache().exec())
        lines = [self.t('shop_coupon_summary', (coupon.gdo_val('coupon_code'),))]
        effects_to_remove, rewards_to_remove = [], []
        while (effect := effects.fetch_object()) is not None:
            effects_to_remove.append(int(effect.gdo_val('effect_id')))
            lines.append(self.t('shop_coupon_effect_row', (effect.gdo_val('effect_id'),
                         effect.gdo_val('effect_position'), effect.gdo_val('effect_type'), effect.gdo_val('effect_value'))))
        while (item := items.fetch_object()) is not None:
            rewards_to_remove.append(int(item.gdo_val('ci_product')))
            lines.append(self.t('shop_coupon_item_row', (item.gdo_val('ci_product'),
                         item.gdo_val('ci_quantity'), item.gdo_val('ci_unit_price'))))
        detail = self.reply('%s', ('\n'.join(lines),))
        if not Application.IS_HTTP:
            return detail
        panel = GDT_Container().vertical().add_fields(
            detail,
            GDT_Link().href(href('shop', 'coupon_crud', f'&id={coupon_id}')).text('shop_edit_coupon'),
            GDT_Link().href(href('shop', 'coupon_effect_set', positional=(coupon_id,))).text('shop_manage_coupon_effects'),
            GDT_Link().href(href('shop', 'coupon_item_set', positional=(coupon_id,))).text('shop_manage_coupon_items'))
        for kind, identifiers in (('effect', effects_to_remove), ('reward', rewards_to_remove)):
            for entry_id in identifiers:
                panel.add_field(GDT_Link().href(href('shop', 'coupon_entry_remove',
                                                     positional=(coupon_id, kind, entry_id)))
                                .text('shop_remove_coupon_' + kind, (entry_id,)))
        return panel
