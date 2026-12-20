from gdo.base.Application import Application
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponUse import GDO_ShopCouponUse
from gdo.shop.StockService import StockService
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation


class ReservationService:
    """Coordinate stock and one optional coupon in the same transaction."""

    @staticmethod
    def release(order):
        """Release only this locked order's unconsumed stock and coupon holds."""
        db = Application.db()
        if not db.is_in_transaction() or order.gdo_val('order_status') != 'pending':
            raise RuntimeError('Release requires a locked pending order')
        order_id = int(order.get_id())
        db.query(f"UPDATE {GDO_ShopReservation.table().gdo_table_name()} "
                 "SET reservation_state='released' "
                 f"WHERE reservation_order={order_id} AND reservation_state='held'")
        db.query(f"UPDATE {GDO_ShopCouponUse.table().gdo_table_name()} "
                 "SET cu_state='released' "
                 f"WHERE cu_order={order_id} AND cu_state='held'")

    @staticmethod
    def reserve(order_id, owner_id, warehouse_id, items, now, expires, coupon_id=None):
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            stock_new = StockService.reserve(order_id, owner_id, warehouse_id, items, now, expires) if items else None
            if coupon_id is not None:
                coupon_new = ReservationService._reserve_coupon(order_id, owner_id, coupon_id, now, expires)
                if stock_new is None:
                    stock_new = coupon_new
                elif coupon_new != stock_new:
                    raise ValueError('Inconsistent prior reservations')
            elif not items:
                raise ValueError('Nothing to reserve')
            else:
                existing = (GDO_ShopCouponUse.table().select().where(f'cu_order={int(order_id)}')
                            .for_update().first().nocache().exec().fetch_object())
                if existing:
                    raise ValueError('Order already has a coupon')
            if owns:
                db.commit()
            return stock_new
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def _reserve_coupon(order_id, owner_id, coupon_id, now, expires):
        order_id, owner_id, coupon_id = int(order_id), int(owner_id), int(coupon_id)
        now, expires = StockService._utc(now), StockService._utc(expires)
        if min(order_id, owner_id, coupon_id) <= 0 or expires <= now:
            raise ValueError('Invalid coupon reservation')
        order = (GDO_Order.table().select().where(f'order_id={order_id} AND order_user={owner_id}')
                 .for_update().first().nocache().exec().fetch_object())
        if not order or order.gdo_val('order_status') != 'pending':
            raise ValueError('Pending order not found')
        table = GDO_ShopCoupon.table()
        coupon = (table.select().where(f'coupon_id={coupon_id}').for_update().first().nocache().exec().fetch_object())
        if not coupon or coupon.gdo_val('coupon_enabled') != '1':
            raise ValueError('Coupon is not available')
        now_text, expires_text = now.strftime('%Y-%m-%d %H:%M:%S'), expires.strftime('%Y-%m-%d %H:%M:%S')
        starts, ends = coupon.gdo_val('coupon_starts'), coupon.gdo_val('coupon_ends')
        if (starts and str(starts)[:19] > now_text) or (ends and str(ends)[:19] <= now_text):
            raise ValueError('Coupon is outside its validity period')
        uses = GDO_ShopCouponUse.table()
        current = uses.select().where(f'cu_order={order_id}').for_update().first().nocache().exec().fetch_object()
        if current:
            if (int(current.gdo_val('cu_coupon')) != coupon_id or current.gdo_val('cu_state') != 'held' or
                    str(current.gdo_val('cu_expires'))[:19] != expires_text):
                raise ValueError('Order already has a different or expired coupon')
            return False
        active = (uses.select().where(f'cu_coupon={coupon_id} AND '
                  f"(cu_state='consumed' OR (cu_state='held' AND cu_expires>{uses.quote(now_text)}))")
                  .for_update().nocache().exec())
        count = 0
        while active.fetch_object() is not None:
            count += 1
        limit = coupon.gdo_val('coupon_limit')
        if limit is not None and count >= int(limit):
            raise ValueError('Coupon redemption limit reached')
        GDO_ShopCouponUse.blank({'cu_order': str(order_id), 'cu_coupon': str(coupon_id),
                                 'cu_state': 'held', 'cu_expires': expires_text}).insert()
        return True

    @staticmethod
    def consume(order_id, owner_id, warehouse_id, items, now, coupon_id=None):
        """Consume matching holds once, or report expiry without changing stock.

        When called inside payment completion, the caller owns the transaction
        and must persist any late-capture exception in that same transaction.
        """
        order_id, owner_id = int(order_id), int(owner_id)
        warehouse_id = int(warehouse_id) if items else None
        now = StockService._utc(now)
        if (min(order_id, owner_id) <= 0 or (warehouse_id is not None and warehouse_id <= 0) or
                (not items and not coupon_id) or
                any(type(pid) is not int or pid <= 0 or type(qty) is not int or qty <= 0
                    for pid, qty in items.items())):
            raise ValueError('Invalid reservation consumption')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            order = (GDO_Order.table().select().where(f'order_id={order_id} AND order_user={owner_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not order or order.gdo_val('order_status') not in ('pending', 'paid'):
                raise ValueError('Order not found')
            if items:
                warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                             .for_update().first().nocache().exec().fetch_object())
                if not warehouse:
                    raise ValueError('Warehouse not found')
            result = (GDO_ShopReservation.table().select().where(f'reservation_order={order_id}')
                      .order('reservation_product ASC').for_update().nocache().exec())
            rows = []
            while (row := result.fetch_object()) is not None:
                rows.append(row)
            found = {int(row.gdo_val('reservation_product')): int(row.gdo_val('reservation_quantity')) for row in rows}
            if found != items or any(int(row.gdo_val('reservation_warehouse')) != warehouse_id for row in rows):
                raise ValueError('Reservations do not match the accepted order')
            stocks = {}
            for product_id in sorted(items):
                stock = (GDO_ShopStock.table().select()
                         .where(f'stock_warehouse={warehouse_id} AND stock_product={product_id}')
                         .for_update().first().nocache().exec().fetch_object())
                if not stock:
                    raise ValueError('Stock not found')
                stocks[product_id] = stock
            use = (GDO_ShopCouponUse.table().select().where(f'cu_order={order_id}')
                   .for_update().first().nocache().exec().fetch_object())
            if (coupon_id is None and use) or (coupon_id is not None and
                    (not use or int(use.gdo_val('cu_coupon')) != int(coupon_id))):
                raise ValueError('Coupon does not match the accepted order')
            states = [row.gdo_val('reservation_state') for row in rows]
            if use:
                states.append(use.gdo_val('cu_state'))
            if all(state == 'consumed' for state in states):
                result = 'already_consumed'
            elif not all(state == 'held' for state in states):
                raise ValueError('Inconsistent reservation states')
            else:
                now_text = now.strftime('%Y-%m-%d %H:%M:%S')
                expiries = [str(row.gdo_val('reservation_expires'))[:19] for row in rows]
                if use:
                    expiries.append(str(use.gdo_val('cu_expires'))[:19])
                if any(expiry <= now_text for expiry in expiries):
                    result = 'expired'
                else:
                    for row in rows:
                        product_id = int(row.gdo_val('reservation_product'))
                        balance = int(stocks[product_id].gdo_val('stock_on_hand'))
                        if balance < items[product_id]:
                            raise ValueError('Stock balance is inconsistent')
                    for row in rows:
                        product_id = int(row.gdo_val('reservation_product'))
                        stock = stocks[product_id]
                        stock.save_val('stock_on_hand', str(int(stock.gdo_val('stock_on_hand')) - items[product_id]))
                        row.save_val('reservation_state', 'consumed')
                    if use:
                        use.save_val('cu_state', 'consumed')
                    result = 'consumed'
            if owns:
                db.commit()
            return result
        except BaseException:
            if owns:
                db.rollback()
            raise
