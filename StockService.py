from datetime import datetime, timezone

from gdo.base.Application import Application
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class StockService:
    """Order-scoped inventory holds; caller must coordinate coupon holds separately."""

    @staticmethod
    def _utc(value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('An aware timestamp is required')
        return value.astimezone(timezone.utc).replace(microsecond=0)

    @staticmethod
    def has_available(product_id, now):
        """Advisory availability for one item, not a stock reservation."""
        product_id = int(product_id)
        now = StockService._utc(now)
        if product_id <= 0:
            raise ValueError('Invalid product')
        balances = (GDO_ShopStock.table().select().where(f'stock_product={product_id}')
                    .nocache().exec())
        holds = GDO_ShopReservation.table()
        cutoff = holds.quote(now.strftime('%Y-%m-%d %H:%M:%S'))
        while (balance := balances.fetch_object()) is not None:
            warehouse_id = int(balance.gdo_val('stock_warehouse'))
            warehouse = (GDO_ShopWarehouse.table().select()
                         .where(f'warehouse_id={warehouse_id} AND warehouse_active=1')
                         .first().nocache().exec().fetch_object())
            if not warehouse:
                continue
            reservations = (holds.select().where(
                f'reservation_warehouse={warehouse_id} AND reservation_product={product_id} '
                f"AND reservation_state='held' AND reservation_expires>{cutoff}").nocache().exec())
            reserved = 0
            while (hold := reservations.fetch_object()) is not None:
                reserved += int(hold.gdo_val('reservation_quantity'))
            if int(balance.gdo_val('stock_on_hand')) > reserved:
                return True
        return False

    @staticmethod
    def set_on_hand(warehouse_id, product_id, quantity, now):
        warehouse_id, product_id = int(warehouse_id), int(product_id)
        now = StockService._utc(now)
        if min(warehouse_id, product_id) <= 0 or type(quantity) is not int or quantity < 0:
            raise ValueError('Invalid stock balance')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                         .for_update().first().nocache().exec().fetch_object())
            if not warehouse or warehouse.gdo_val('warehouse_active') != '1':
                raise ValueError('Warehouse is not available')
            from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
            product = (GDO_ShopProduct.table().select().where(f'product_id={product_id}')
                       .for_update().first().nocache().exec().fetch_object())
            if not product:
                raise ValueError('Product not found')
            stocks = GDO_ShopStock.table()
            stock = (stocks.select().where(f'stock_warehouse={warehouse_id} AND stock_product={product_id}')
                     .for_update().first().nocache().exec().fetch_object())
            reservations = GDO_ShopReservation.table()
            cutoff = reservations.quote(now.strftime('%Y-%m-%d %H:%M:%S'))
            result = (reservations.select().where(f'reservation_warehouse={warehouse_id} AND '
                      f"reservation_product={product_id} AND reservation_state='held' AND reservation_expires>{cutoff}")
                      .for_update().nocache().exec())
            held = 0
            while (row := result.fetch_object()) is not None:
                held += int(row.gdo_val('reservation_quantity'))
            if quantity < held:
                raise ValueError('Stock cannot be lower than active reservations')
            if stock:
                stock.save_val('stock_on_hand', str(quantity))
            else:
                GDO_ShopStock.blank({'stock_warehouse': str(warehouse_id), 'stock_product': str(product_id),
                                     'stock_on_hand': str(quantity)}).insert()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def reserve(order_id, owner_id, warehouse_id, items, now, expires):
        order_id, owner_id, warehouse_id = int(order_id), int(owner_id), int(warehouse_id)
        now, expires = StockService._utc(now), StockService._utc(expires)
        if min(order_id, owner_id, warehouse_id) <= 0 or not items or expires <= now:
            raise ValueError('Invalid reservation')
        if any(type(product_id) is not int or product_id <= 0 or type(quantity) is not int or quantity <= 0
               for product_id, quantity in items.items()):
            raise ValueError('Invalid reservation quantities')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            order = (GDO_Order.table().select().where(f'order_id={order_id} AND order_user={owner_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not order or order.gdo_val('order_status') != 'pending':
                raise ValueError('Pending order not found')
            warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                         .for_update().first().nocache().exec().fetch_object())
            if not warehouse or warehouse.gdo_val('warehouse_active') != '1':
                raise ValueError('Warehouse is not available')
            reservations = GDO_ShopReservation.table()
            existing = (reservations.select().where(f'reservation_order={order_id}').for_update()
                        .nocache().exec())
            prior = []
            while (row := existing.fetch_object()) is not None:
                prior.append(row)
            if prior:
                expected = {int(row.gdo_val('reservation_product')): int(row.gdo_val('reservation_quantity')) for row in prior}
                timestamp = expires.strftime('%Y-%m-%d %H:%M:%S')
                if (expected != items or any(row.gdo_val('reservation_state') != 'held' or
                                             int(row.gdo_val('reservation_warehouse')) != warehouse_id or
                                             str(row.gdo_val('reservation_expires'))[:19] != timestamp for row in prior)
                        or now >= expires):
                    raise ValueError('Order already has different or expired reservations')
                if owns:
                    db.commit()
                return False
            stocks = GDO_ShopStock.table()
            locked = {}
            for product_id in sorted(items):
                stock = (stocks.select().where(f'stock_warehouse={warehouse_id} AND stock_product={product_id}').for_update()
                         .first().nocache().exec().fetch_object())
                if stock is None:
                    raise ValueError('Stock is not configured')
                locked[product_id] = stock
            cutoff = reservations.quote(now.strftime('%Y-%m-%d %H:%M:%S'))
            for product_id, quantity in sorted(items.items()):
                holds = (reservations.select().where(f'reservation_warehouse={warehouse_id} AND reservation_product={product_id} '
                         f"AND reservation_state='held' AND reservation_expires>{cutoff}")
                         .for_update().nocache().exec())
                held = 0
                while (hold := holds.fetch_object()) is not None:
                    held += int(hold.gdo_val('reservation_quantity'))
                if int(locked[product_id].gdo_val('stock_on_hand')) - held < quantity:
                    raise ValueError('Insufficient available stock')
            for product_id, quantity in sorted(items.items()):
                GDO_ShopReservation.blank({'reservation_order': str(order_id), 'reservation_product': str(product_id),
                                           'reservation_warehouse': str(warehouse_id),
                                           'reservation_quantity': str(quantity), 'reservation_state': 'held',
                                           'reservation_expires': expires.strftime('%Y-%m-%d %H:%M:%S')}).insert()
            if owns:
                db.commit()
            return True
        except BaseException:
            if owns:
                db.rollback()
            raise
