from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class CouponService:
    """Preview ordered net discounts; this does not reserve or redeem a coupon."""

    @staticmethod
    def prepare(code, now, lock=False):
        """Load a valid coupon and server-controlled effects/reward lines."""
        import re
        from gdo.base.Application import Application
        from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
        from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
        from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
        from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
        from gdo.shop.GDO_ShopCouponUse import GDO_ShopCouponUse
        from gdo.shop.StockService import StockService

        if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', code, flags=re.ASCII):
            raise ValueError('Invalid coupon code')
        now_text = StockService._utc(now).strftime('%Y-%m-%d %H:%M:%S')
        if lock and not Application.db().is_in_transaction():
            raise ValueError('Locking a coupon requires a transaction')
        table = GDO_ShopCoupon.table()
        query = table.select().where(f'coupon_code={table.quote(code)}').first().nocache()
        coupon = (query.for_update() if lock else query).exec().fetch_object()
        if not coupon or coupon.gdo_val('coupon_enabled') != '1':
            raise ValueError('Coupon is unavailable')
        starts, ends = coupon.gdo_val('coupon_starts'), coupon.gdo_val('coupon_ends')
        if (starts and str(starts)[:19] > now_text) or (ends and str(ends)[:19] <= now_text):
            raise ValueError('Coupon is outside its validity period')
        coupon_id = int(coupon.get_id())
        limit = coupon.gdo_val('coupon_limit')
        if limit is not None:
            uses = GDO_ShopCouponUse.table()
            query = (uses.select().where(f'cu_coupon={coupon_id} AND '
                     f"(cu_state='consumed' OR (cu_state='held' AND cu_expires>{uses.quote(now_text)}))").nocache())
            result = (query.for_update() if lock else query).exec()
            active = 0
            while result.fetch_object() is not None:
                active += 1
            if active >= int(limit):
                raise ValueError('Coupon redemption limit reached')
        query = (GDO_ShopCouponEffect.table().select().where(f'effect_coupon={coupon_id}')
                 .order('effect_position ASC, effect_id ASC').nocache())
        effects_result = (query.for_update() if lock else query).exec()
        effects = []
        while (effect := effects_result.fetch_object()) is not None:
            effects.append({'type': effect.gdo_val('effect_type'), 'value': effect.gdo_val('effect_value')})
        query = (GDO_ShopCouponItem.table().select().where(f'ci_coupon={coupon_id}')
                 .order('ci_product ASC').nocache())
        reward_result = (query.for_update() if lock else query).exec()
        rewards = []
        while (reward := reward_result.fetch_object()) is not None:
            product_id = int(reward.gdo_val('ci_product'))
            query = (GDO_ShopProduct.table().select().where(f'product_id={product_id}')
                     .first().nocache())
            product = (query.for_update() if lock else query).exec().fetch_object()
            if not product or product.gdo_val('product_published') != '1':
                raise ValueError('Coupon reward is unavailable')
            rewards.append({'product_id': product_id, 'name': product.gdo_val('product_name'),
                            'quantity': int(reward.gdo_val('ci_quantity')), 'unit_price': reward.gdo_val('ci_unit_price'),
                            'tax_category': product.gdo_val('product_tax_category'),
                            'product_type': 'physical' if product.gdo_val('product_needs_shipping') == '1' else 'digital',
                            'weight': product.gdo_val('product_weight'), 'weight_unit': product.gdo_val('product_weight_unit'),
                            'discountable': False, 'coupon_reward': True})
            rewards[-1]['after_paid'] = product.gdo_val('prod_after_paid')
        if not effects and not rewards:
            raise ValueError('Coupon has no effects')
        return {'id': coupon_id, 'code': coupon.gdo_val('coupon_code'), 'effects': effects, 'rewards': rewards}

    @staticmethod
    def discounts(lines, effects):
        cents = Decimal('0.01')
        amounts = []
        for line in lines:
            try:
                value = Decimal(str(line['net']))
                product_id = int(line['product_id'])
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError('Invalid coupon line') from exc
            is_charge = line.get('kind') == 'charge'
            if (not value.is_finite() or value < 0 or value != value.quantize(cents)
                    or (product_id != 0 if is_charge else product_id <= 0)):
                raise ValueError('Invalid coupon line')
            amounts.append(value)
        remaining = amounts[:]
        for effect in effects:
            try:
                value = Decimal(str(effect['value']))
                kind = effect['type']
                eligible = effect.get('product_ids')
                eligible = None if eligible is None else {int(item) for item in eligible}
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError('Invalid coupon effect') from exc
            if not value.is_finite() or value < 0 or kind not in ('percent', 'fixed'):
                raise ValueError('Invalid coupon effect')
            if kind == 'percent' and value > 100:
                raise ValueError('Percentage cannot exceed 100')
            if kind == 'fixed' and value != value.quantize(cents):
                raise ValueError('Fixed discount must use whole cents')
            if kind == 'fixed':
                value = value.quantize(cents)
            for index, line in enumerate(lines):
                # Fee eligibility needs an explicit policy; V1 discounts goods only.
                if line.get('kind') == 'charge':
                    continue
                if line.get('discountable') is False:
                    continue
                if eligible is not None and int(line['product_id']) not in eligible:
                    continue
                if kind == 'percent':
                    discount = (remaining[index] * value / Decimal('100')).quantize(cents, rounding=ROUND_HALF_UP)
                else:
                    discount = min(remaining[index], value)
                    value -= discount
                remaining[index] -= discount
        return [original - final for original, final in zip(amounts, remaining)]
