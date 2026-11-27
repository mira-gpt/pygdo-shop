from decimal import Decimal, InvalidOperation
from datetime import datetime
import re

from gdo.base.Application import Application
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class CouponAdminService:
    @staticmethod
    def validate_coupon(values):
        values = dict(values)
        code = values.get('coupon_code')
        if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', code, flags=re.ASCII):
            raise ValueError('Invalid coupon code')
        dates = []
        for key in ('coupon_starts', 'coupon_ends'):
            text = values.get(key)
            if text:
                try:
                    parsed = datetime.strptime(text, '%Y-%m-%d %H:%M:%S')
                    if parsed.strftime('%Y-%m-%d %H:%M:%S') != text:
                        raise ValueError
                except (TypeError, ValueError) as exc:
                    raise ValueError('Coupon dates must be UTC YYYY-MM-DD HH:MM:SS') from exc
            else:
                parsed = None
                values[key] = None
            dates.append(parsed)
        if dates[0] and dates[1] and dates[1] <= dates[0]:
            raise ValueError('Coupon end must follow start')
        if values.get('coupon_enabled') not in ('0', '1'):
            raise ValueError('Invalid coupon status')
        limit = values.get('coupon_limit')
        if limit not in (None, '') and (not str(limit).isdigit() or int(limit) > 4294967295):
            raise ValueError('Invalid coupon limit')
        values['coupon_limit'] = str(int(limit)) if limit not in (None, '') else None
        return values

    @staticmethod
    def _coupon(coupon_id):
        coupon = (GDO_ShopCoupon.table().select().where(f'coupon_id={coupon_id}')
                  .for_update().first().nocache().exec().fetch_object())
        if not coupon:
            raise ValueError('Coupon not found')
        return coupon

    @staticmethod
    def set_effect(coupon_id, position, kind, value):
        coupon_id, position = int(coupon_id), int(position)
        try:
            value = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError('Invalid coupon effect') from exc
        if (coupon_id <= 0 or position < 0 or position > 4294967295 or not value.is_finite() or value < 0 or value >= Decimal('1e15') or
                kind not in ('percent', 'fixed') or (kind == 'percent' and value > 100) or
                (kind == 'fixed' and value != value.quantize(Decimal('0.01')))):
            raise ValueError('Invalid coupon effect')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            CouponAdminService._coupon(coupon_id)
            table = GDO_ShopCouponEffect.table()
            result = (table.select().where(f'effect_coupon={coupon_id} AND effect_position={position}')
                      .for_update().nocache().exec())
            row = result.fetch_object()
            if row is not None and result.fetch_object() is not None:
                raise ValueError('Multiple effects occupy this position')
            if row:
                row.save_vals({'effect_type': kind, 'effect_value': str(value)})
            else:
                GDO_ShopCouponEffect.blank({'effect_coupon': str(coupon_id), 'effect_position': str(position),
                                           'effect_type': kind, 'effect_value': str(value)}).insert()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def set_reward(coupon_id, product_id, quantity, unit_price):
        coupon_id, product_id = int(coupon_id), int(product_id)
        try:
            price = Decimal(str(unit_price))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError('Invalid reward price') from exc
        if (min(coupon_id, product_id) <= 0 or type(quantity) is not int or not 1 <= quantity <= 4294967295 or
                not price.is_finite() or price < 0 or price >= Decimal('1e15') or price != price.quantize(Decimal('0.01'))):
            raise ValueError('Invalid reward')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            CouponAdminService._coupon(coupon_id)
            product = (GDO_ShopProduct.table().select().where(f'product_id={product_id}')
                       .for_update().first().nocache().exec().fetch_object())
            if not product:
                raise ValueError('Reward product not found')
            table = GDO_ShopCouponItem.table()
            row = (table.select().where(f'ci_coupon={coupon_id} AND ci_product={product_id}')
                   .for_update().first().nocache().exec().fetch_object())
            if row:
                row.save_vals({'ci_quantity': str(quantity), 'ci_unit_price': str(price)})
            else:
                GDO_ShopCouponItem.blank({'ci_coupon': str(coupon_id), 'ci_product': str(product_id),
                                          'ci_quantity': str(quantity), 'ci_unit_price': str(price)}).insert()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def remove(coupon_id, entry_id, kind):
        coupon_id, entry_id = int(coupon_id), int(entry_id)
        if min(coupon_id, entry_id) <= 0 or kind not in ('effect', 'reward'):
            raise ValueError('Invalid coupon entry')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            CouponAdminService._coupon(coupon_id)
            if kind == 'effect':
                table = GDO_ShopCouponEffect.table()
                where = f'effect_coupon={coupon_id} AND effect_id={entry_id}'
            else:
                table = GDO_ShopCouponItem.table()
                where = f'ci_coupon={coupon_id} AND ci_product={entry_id}'
            row = table.select().where(where).for_update().first().nocache().exec().fetch_object()
            if not row:
                raise ValueError('Coupon entry not found')
            row.delete()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise
