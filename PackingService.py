class PackingService:
    @staticmethod
    def package_options(order, now):
        """Return packaging products with current stock in the order's warehouse."""
        from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
        from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
        from gdo.shop.GDO_ShopStock import GDO_ShopStock
        from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
        from gdo.shop.StockService import StockService

        purchase = order.get_item()
        if not isinstance(purchase, GDO_ShopPurchase) or purchase.gdo_val('purchase_owner') != order.gdo_val('order_user'):
            raise ValueError('Order is not a shop purchase')
        if not purchase.gdo_needs_shipping(order):
            return {}
        warehouse_id = int(purchase.gdo_val('purchase_warehouse'))
        now = StockService._utc(now)
        balances = (GDO_ShopStock.table().select().where(f'stock_warehouse={warehouse_id}')
                    .order('stock_product ASC').nocache().exec())
        reservations = GDO_ShopReservation.table()
        cutoff = reservations.quote(now.strftime('%Y-%m-%d %H:%M:%S'))
        options = {}
        while (stock := balances.fetch_object()) is not None:
            product_id = int(stock.gdo_val('stock_product'))
            product = (GDO_ShopProduct.table().select().where(f'product_id={product_id} AND product_packaging=1')
                       .first().nocache().exec().fetch_object())
            if not product:
                continue
            rows = (reservations.select().where(f'reservation_warehouse={warehouse_id} AND '
                    f"reservation_product={product_id} AND reservation_state='held' AND reservation_expires>{cutoff}")
                    .nocache().exec())
            held = 0
            while (row := rows.fetch_object()) is not None:
                held += int(row.gdo_val('reservation_quantity'))
            available = int(stock.gdo_val('stock_on_hand')) - held
            options[str(product_id)] = f"{product.gdo_val('product_name')} (available: {available})"
        return options

    @staticmethod
    def package_weight(empty_weight, empty_unit, item_weight, item_unit, quantity):
        """Return exact weight in the box unit, or None when evidence is missing."""
        from decimal import Decimal, InvalidOperation
        if empty_weight is None or not empty_unit:
            return None
        if type(quantity) is not int or quantity < 0:
            raise ValueError('Invalid package quantity')
        if quantity and (item_weight is None or not item_unit or item_unit != empty_unit):
            return None
        try:
            box = Decimal(str(empty_weight))
            item = Decimal(str(item_weight)) if quantity else Decimal(0)
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError('Invalid package weight') from exc
        if not box.is_finite() or not item.is_finite() or box < 0 or item < 0:
            raise ValueError('Invalid package weight')
        return box + item * quantity

    @staticmethod
    def _lock_package(package_id):
        from gdo.payment.GDO_Order import GDO_Order
        from gdo.shop.GDO_ShopPackage import GDO_ShopPackage

        package_id = int(package_id)
        if package_id <= 0:
            raise ValueError('Invalid package')
        package = (GDO_ShopPackage.table().select().where(f'package_id={package_id}')
                   .first().nocache().exec().fetch_object())
        if not package:
            raise ValueError('Package not found')
        order_id = int(package.gdo_val('package_order'))
        order = (GDO_Order.table().select().where(f'order_id={order_id}').for_update()
                 .first().nocache().exec().fetch_object())
        if not order or order.payment_environment() != 'live' or order.gdo_val('order_status') != 'paid':
            raise ValueError('Order is not paid')
        package = (GDO_ShopPackage.table().select().where(f'package_id={package_id} AND package_order={order_id}')
                   .for_update().first().nocache().exec().fetch_object())
        if not package:
            raise ValueError('Package not found')
        return package

    @staticmethod
    def unassign_order_line(package_id, order_item_id, quantity):
        """Remove units from a draft parcel; merchant authorization is required."""
        from gdo.base.Application import Application
        from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem

        package_id, order_item_id = int(package_id), int(order_item_id)
        if min(package_id, order_item_id) <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError('Invalid unpacking request')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            package = PackingService._lock_package(package_id)
            if package.gdo_val('package_status') != 'draft':
                raise ValueError('Package cannot be changed')
            row = (GDO_ShopPackageItem.table().select()
                   .where(f'pi_package={package_id} AND pi_order_item={order_item_id}')
                   .for_update().first().nocache().exec().fetch_object())
            if not row or quantity > int(row.gdo_val('pi_quantity')):
                raise ValueError('Not enough units in package')
            left = int(row.gdo_val('pi_quantity')) - quantity
            if left:
                row.save_val('pi_quantity', str(left))
            else:
                row.delete()
            from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
            line = (GDO_ShopOrderItem.table().select().where(f'order_item_id={order_item_id}')
                    .first().nocache().exec().fetch_object())
            if not line:
                raise ValueError('Order line not found')
            weight = PackingService.package_weight(package.gdo_val('package_empty_weight'),
                                                   package.gdo_val('package_weight_unit'),
                                                   line.gdo_val('order_item_weight'),
                                                   line.gdo_val('order_item_weight_unit'), left)
            package.save_val('package_weight', str(weight) if weight is not None else None)
            if owns:
                db.commit()
            return left
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def dispatch(package_id):
        """Record a merchant-confirmed dispatch once; no carrier is contacted."""
        from gdo.base.Application import Application
        from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem

        package_id = int(package_id)
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            package = PackingService._lock_package(package_id)
            state = package.gdo_val('package_status')
            if state == 'dispatched':
                if owns:
                    db.commit()
                return False
            if state not in ('draft', 'packed'):
                raise ValueError('Package cannot be dispatched')
            row = (GDO_ShopPackageItem.table().select().where(f'pi_package={package_id}')
                   .for_update().first().nocache().exec().fetch_object())
            if not row:
                raise ValueError('Cannot dispatch an empty package')
            package.save_val('package_status', 'dispatched')
            if owns:
                db.commit()
            return True
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def cancel_empty_package(package_id, now):
        """Cancel an empty draft once and return its box to its warehouse."""
        from gdo.base.Application import Application
        from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
        from gdo.shop.GDO_ShopStock import GDO_ShopStock
        from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
        from gdo.shop.StockService import StockService

        now = StockService._utc(now)
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            package = PackingService._lock_package(package_id)
            state = package.gdo_val('package_status')
            if state == 'cancelled':
                if owns:
                    db.commit()
                return False
            if state != 'draft':
                raise ValueError('Only an empty draft parcel can be cancelled')
            package_id = int(package.get_id())
            assigned = (GDO_ShopPackageItem.table().select().where(f'pi_package={package_id}')
                        .for_update().first().nocache().exec().fetch_object())
            if assigned:
                raise ValueError('Unpack the parcel before cancellation')
            warehouse_id, product_id = int(package.gdo_val('package_warehouse')), int(package.gdo_val('package_product'))
            warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                         .for_update().first().nocache().exec().fetch_object())
            stock = (GDO_ShopStock.table().select()
                     .where(f'stock_warehouse={warehouse_id} AND stock_product={product_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not warehouse or not stock:
                raise ValueError('Packaging stock is unavailable')
            StockService.set_on_hand(warehouse_id, product_id, int(stock.gdo_val('stock_on_hand')) + 1, now)
            package.save_val('package_status', 'cancelled')
            if owns:
                db.commit()
            return True
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def create_package(order_id, package_product_id, request_key, now):
        """Create one parcel and consume one box, idempotently per request key.

        The caller must enforce merchant authorization. The request key is a
        unique, stable token generated for one packing action.
        """
        import re
        from gdo.base.Application import Application
        from gdo.payment.GDO_Order import GDO_Order
        from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
        from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
        from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
        from gdo.shop.GDO_ShopStock import GDO_ShopStock
        from gdo.shop.StockService import StockService

        order_id, package_product_id = int(order_id), int(package_product_id)
        if (min(order_id, package_product_id) <= 0 or not isinstance(request_key, str) or
                not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', request_key, flags=re.ASCII)):
            raise ValueError('Invalid parcel request')
        now = StockService._utc(now)
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            order = (GDO_Order.table().select().where(f'order_id={order_id}').for_update()
                     .first().nocache().exec().fetch_object())
            if not order or order.payment_environment() != 'live' or order.gdo_val('order_status') != 'paid':
                raise ValueError('Order is not paid')
            packages = GDO_ShopPackage.table()
            existing = (packages.select().where(f'package_request={packages.quote(request_key)}')
                        .for_update().first().nocache().exec().fetch_object())
            if existing:
                if (int(existing.gdo_val('package_order')) != order_id or
                        int(existing.gdo_val('package_product')) != package_product_id):
                    raise ValueError('Request key belongs to another parcel')
                if owns:
                    db.commit()
                return existing
            purchase = order.get_item()
            if not isinstance(purchase, GDO_ShopPurchase) or purchase.gdo_val('purchase_owner') != order.gdo_val('order_user'):
                raise ValueError('Order is not a shop purchase')
            if not purchase.gdo_needs_shipping(order):
                raise ValueError('Order does not need shipping')
            warehouse_id = int(purchase.gdo_val('purchase_warehouse'))
            product = (GDO_ShopProduct.table().select().where(f'product_id={package_product_id}')
                       .first().nocache().exec().fetch_object())
            if not product or product.gdo_val('product_packaging') != '1':
                raise ValueError('Packaging product not found')
            stock = (GDO_ShopStock.table().select()
                     .where(f'stock_warehouse={warehouse_id} AND stock_product={package_product_id}')
                     .first().nocache().exec().fetch_object())
            if not stock or int(stock.gdo_val('stock_on_hand')) < 1:
                raise ValueError('Packaging stock is unavailable')
            # Locking and active-hold validation happen inside set_on_hand.
            # Read the balance again under that same transaction's warehouse
            # lock to avoid losing a concurrent stock adjustment.
            from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
            warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                         .for_update().first().nocache().exec().fetch_object())
            if not warehouse or warehouse.gdo_val('warehouse_active') != '1':
                raise ValueError('Warehouse not available')
            stock = (GDO_ShopStock.table().select()
                     .where(f'stock_warehouse={warehouse_id} AND stock_product={package_product_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not stock or int(stock.gdo_val('stock_on_hand')) < 1:
                raise ValueError('Packaging stock is unavailable')
            StockService.set_on_hand(warehouse_id, package_product_id, int(stock.gdo_val('stock_on_hand')) - 1, now)
            values = {'package_request': request_key, 'package_order': str(order_id),
                      'package_product': str(package_product_id), 'package_warehouse': str(warehouse_id),
                      'package_name': product.gdo_val('product_name'), 'package_cost': product.gdo_val('product_cost'),
                      'package_status': 'draft'}
            for name in ('width', 'depth', 'height', 'dimension_unit', 'weight', 'weight_unit'):
                values['package_' + name] = product.gdo_val('product_' + name)
            values['package_empty_weight'] = product.gdo_val('product_weight')
            package = GDO_ShopPackage.blank(values).insert()
            if owns:
                db.commit()
            return package
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def assign_order_line(package_id, order_item_id, quantity):
        """Atomically pack a line into a draft parcel for a paid order.

        This first implementation allows one product type per parcel because
        homogeneous capacities do not establish whether mixed products fit.
        The caller is responsible for checking merchant authorization.
        """
        from gdo.base.Application import Application
        from gdo.payment.GDO_Order import GDO_Order
        from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
        from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
        from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
        from gdo.shop.GDO_ShopPackageCapacity import GDO_ShopPackageCapacity

        package_id, order_item_id = int(package_id), int(order_item_id)
        if min(package_id, order_item_id) <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError('Invalid packing request')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            # Read the order identity first; all writers then lock the order
            # before parcel or line rows, serializing competing packing work.
            package = (GDO_ShopPackage.table().select().where(f'package_id={package_id}')
                       .first().nocache().exec().fetch_object())
            if not package:
                raise ValueError('Package not found')
            order_id = int(package.gdo_val('package_order'))
            order = (GDO_Order.table().select().where(f'order_id={order_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not order or order.payment_environment() != 'live' or order.gdo_val('order_status') != 'paid':
                raise ValueError('Order is not paid')
            package = (GDO_ShopPackage.table().select().where(f'package_id={package_id} AND package_order={order_id}')
                       .for_update().first().nocache().exec().fetch_object())
            if not package or package.gdo_val('package_status') != 'draft':
                raise ValueError('Package cannot be changed')
            line = (GDO_ShopOrderItem.table().select()
                    .where(f'order_item_id={order_item_id} AND order_item_order={order_id}')
                    .for_update().first().nocache().exec().fetch_object())
            if not line or line.gdo_val('order_item_shipping') != '1':
                raise ValueError('Physical order line not found')
            product_id = int(line.gdo_val('order_item_product'))
            package_product = int(package.gdo_val('package_product'))
            capacity = (GDO_ShopPackageCapacity.table().select()
                        .where(f'pc_package={package_product} AND pc_product={product_id}')
                        .first().nocache().exec().fetch_object())
            if not capacity:
                raise ValueError('Package capacity is not configured')
            items = GDO_ShopPackageItem.table()
            contents = (items.select().where(f'pi_package={package_id}').for_update().nocache().exec())
            used = 0
            while (content := contents.fetch_object()) is not None:
                if int(content.gdo_val('pi_order_item')) != order_item_id:
                    raise ValueError('Mixed parcels are not supported by homogeneous capacity')
                used += int(content.gdo_val('pi_quantity'))
            all_assignments = (items.select().where(f'pi_order_item={order_item_id}')
                               .for_update().nocache().exec())
            packed = dispatched = 0
            while (assignment := all_assignments.fetch_object()) is not None:
                other_id = int(assignment.gdo_val('pi_package'))
                other = (GDO_ShopPackage.table().select().where(f'package_id={other_id} AND package_order={order_id}')
                         .first().nocache().exec().fetch_object())
                if not other:
                    raise ValueError('Invalid parcel assignment')
                state = other.gdo_val('package_status')
                if state in ('draft', 'packed'):
                    packed += int(assignment.gdo_val('pi_quantity'))
                elif state == 'dispatched':
                    dispatched += int(assignment.gdo_val('pi_quantity'))
                else:
                    raise ValueError('Unknown parcel status')
            left = PackingService.assign(int(line.gdo_val('order_item_quantity')),
                                         int(line.gdo_val('order_item_cancelled') or 0),
                                         dispatched, packed, quantity, package_used=used,
                                         package_capacity=int(capacity.gdo_val('pc_quantity')))
            existing = (items.select().where(f'pi_package={package_id} AND pi_order_item={order_item_id}')
                        .for_update().first().nocache().exec().fetch_object())
            if existing:
                existing.save_val('pi_quantity', str(int(existing.gdo_val('pi_quantity')) + quantity))
            else:
                GDO_ShopPackageItem.blank({'pi_package': str(package_id), 'pi_order_item': str(order_item_id),
                                           'pi_quantity': str(quantity)}).insert()
            weight = PackingService.package_weight(package.gdo_val('package_empty_weight'),
                                                   package.gdo_val('package_weight_unit'),
                                                   line.gdo_val('order_item_weight'),
                                                   line.gdo_val('order_item_weight_unit'), used + quantity)
            package.save_val('package_weight', str(weight) if weight is not None else None)
            if owns:
                db.commit()
            return left
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def set_capacity(package_id, product_id, quantity):
        from gdo.base.Application import Application
        from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
        from gdo.shop.GDO_ShopPackageCapacity import GDO_ShopPackageCapacity

        package_id, product_id = int(package_id), int(product_id)
        if min(package_id, product_id) <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError('Invalid capacity')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            products = GDO_ShopProduct.table()
            package = (products.select().where(f'product_id={package_id}').for_update()
                       .first().nocache().exec().fetch_object())
            if not package or package.gdo_val('product_packaging') != '1':
                raise ValueError('Packaging product not found')
            product = (products.select().where(f'product_id={product_id}').first().nocache().exec().fetch_object())
            if not product:
                raise ValueError('Product not found')
            table = GDO_ShopPackageCapacity.table()
            row = (table.select().where(f'pc_package={package_id} AND pc_product={product_id}')
                   .for_update().first().nocache().exec().fetch_object())
            if row:
                row.save_val('pc_quantity', str(quantity))
            else:
                GDO_ShopPackageCapacity.blank({'pc_package': str(package_id), 'pc_product': str(product_id),
                                              'pc_quantity': str(quantity)}).insert()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def shipment_progress(order_id):
        """Count dispatched and required physical units without changing history."""
        from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
        from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
        from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem

        order_id = int(order_id)
        if order_id <= 0:
            raise ValueError('Invalid order')
        lines = (GDO_ShopOrderItem.table().select().where(f'order_item_order={order_id}')
                 .nocache().exec())
        shipped = required = 0
        while (line := lines.fetch_object()) is not None:
            if line.gdo_val('order_item_shipping') != '1':
                continue
            ordered = int(line.gdo_val('order_item_quantity'))
            cancelled = int(line.gdo_val('order_item_cancelled') or 0)
            line_shipped = 0
            line_packed = 0
            assignments = (GDO_ShopPackageItem.table().select()
                           .where(f'pi_order_item={int(line.get_id())}').nocache().exec())
            while (assignment := assignments.fetch_object()) is not None:
                parcel_id = int(assignment.gdo_val('pi_package'))
                parcel = (GDO_ShopPackage.table().select()
                          .where(f'package_id={parcel_id} AND package_order={order_id}')
                          .first().nocache().exec().fetch_object())
                if not parcel:
                    raise ValueError('Invalid parcel assignment')
                quantity = int(assignment.gdo_val('pi_quantity'))
                state = parcel.gdo_val('package_status')
                if state == 'dispatched':
                    line_shipped += quantity
                elif state in ('draft', 'packed'):
                    line_packed += quantity
                else:
                    raise ValueError('Invalid parcel state')
            PackingService.remaining(ordered, cancelled, line_shipped, line_packed)
            shipped += line_shipped
            required += ordered - cancelled
        return shipped, required

    @staticmethod
    def remaining(ordered, cancelled, dispatched, packed, needs_shipping=True):
        """Return physical units available to pack; returns do not create new units."""
        counts = (ordered, cancelled, dispatched, packed)
        if any(type(value) is not int or value < 0 for value in counts):
            raise ValueError('Quantities must be non-negative integers')
        if cancelled + dispatched + packed > ordered:
            raise ValueError('Committed quantities exceed order quantity')
        if not needs_shipping:
            if packed or dispatched:
                raise ValueError('Digital items cannot be packed or dispatched')
            return 0
        return ordered - cancelled - dispatched - packed

    @staticmethod
    def assign(ordered, cancelled, dispatched, packed, requested, needs_shipping=True,
               package_used=None, package_capacity=None):
        if type(requested) is not int or requested <= 0:
            raise ValueError('Packing quantity must be positive')
        remaining = PackingService.remaining(ordered, cancelled, dispatched, packed, needs_shipping)
        if requested > remaining:
            raise ValueError('Packing quantity exceeds the remaining amount')
        if (package_used is None) != (package_capacity is None):
            raise ValueError('Package usage and capacity must be supplied together')
        if package_capacity is not None:
            if (type(package_used) is not int or type(package_capacity) is not int or
                    package_used < 0 or package_capacity <= 0 or package_used + requested > package_capacity):
                raise ValueError('Packing quantity exceeds the configured package capacity')
        return remaining - requested
