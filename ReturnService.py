import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone

from gdo.base.Application import Application
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
from gdo.shop.GDO_ShopReturn import GDO_ShopReturn


class ReturnService:
    @staticmethod
    def record_external_refund(return_id, staff_id, reference, now):
        """Record a staff assertion; this does not verify or initiate payment."""
        return_id, staff_id = int(return_id), int(staff_id)
        if (min(return_id, staff_id) <= 0 or not isinstance(reference, str) or
                not re.fullmatch(r'[A-Za-z0-9._:/-]{1,64}', reference, flags=re.ASCII) or
                not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None):
            raise ValueError('Invalid refund record')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            row = (GDO_ShopReturn.table().select().where(f'return_id={return_id}').for_update()
                   .first().nocache().exec().fetch_object())
            if not row:
                raise ValueError('Return not found')
            if row.gdo_val('return_state') == 'refund_recorded':
                if row.gdo_val('return_refund_ref') != reference:
                    raise ValueError('Return already has a different refund reference')
                if owns:
                    db.commit()
                return False
            if row.gdo_val('return_state') != 'pending':
                raise ValueError('Return is not pending')
            row.save_vals({'return_state': 'refund_recorded', 'return_refund_ref': reference,
                           'return_recorded_by': str(staff_id),
                           'return_recorded_at': now.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')})
            if owns:
                db.commit()
            return True
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def allocation(total, quantity, before, added):
        """Allocate cents cumulatively; returning all units returns the line total."""
        amount = Decimal(str(total))
        if (not amount.is_finite() or amount < 0 or type(quantity) is not int or quantity <= 0 or
                type(before) is not int or type(added) is not int or before < 0 or added <= 0 or
                before + added > quantity):
            raise ValueError('Invalid return allocation')
        cents = Decimal('0.01')
        if amount != amount.quantize(cents):
            raise ValueError('Return total must use whole cents')
        previous = (amount * before / quantity).quantize(cents, rounding=ROUND_HALF_UP)
        current = (amount * (before + added) / quantity).quantize(cents, rounding=ROUND_HALF_UP)
        return current - previous

    @staticmethod
    def record(order_id, line_id, quantity, request_key):
        """Record a merchant-confirmed return and pending credit; do not pay out."""
        order_id, line_id = int(order_id), int(line_id)
        if (min(order_id, line_id) <= 0 or type(quantity) is not int or quantity <= 0 or
                not isinstance(request_key, str) or
                not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', request_key, flags=re.ASCII)):
            raise ValueError('Invalid return request')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            order = (GDO_Order.table().select().where(f'order_id={order_id}').for_update()
                     .first().nocache().exec().fetch_object())
            if not order or order.payment_environment() != 'live' or order.gdo_val('order_status') != 'paid':
                raise ValueError('Paid order not found')
            table = GDO_ShopReturn.table()
            existing = (table.select().where(f'return_request={table.quote(request_key)}')
                        .for_update().first().nocache().exec().fetch_object())
            if existing:
                if (int(existing.gdo_val('return_order')) != order_id or
                        int(existing.gdo_val('return_line')) != line_id or
                        int(existing.gdo_val('return_quantity')) != quantity):
                    raise ValueError('Return request key already belongs to another action')
                if owns:
                    db.commit()
                return existing
            line = (GDO_ShopOrderItem.table().select()
                    .where(f'order_item_id={line_id} AND order_item_order={order_id}')
                    .for_update().first().nocache().exec().fetch_object())
            if not line or line.gdo_val('order_item_shipping') != '1':
                raise ValueError('Physical order line not found')
            assignments = (GDO_ShopPackageItem.table().select().where(f'pi_order_item={line_id}')
                           .for_update().nocache().exec())
            dispatched = 0
            while (assignment := assignments.fetch_object()) is not None:
                package_id = int(assignment.gdo_val('pi_package'))
                package = (GDO_ShopPackage.table().select()
                           .where(f'package_id={package_id} AND package_order={order_id}')
                           .first().nocache().exec().fetch_object())
                if not package:
                    raise ValueError('Invalid parcel assignment')
                if package.gdo_val('package_status') == 'dispatched':
                    dispatched += int(assignment.gdo_val('pi_quantity'))
            returns = table.select().where(f'return_order={order_id} AND return_line={line_id}').for_update().nocache().exec()
            returned = 0
            while (previous := returns.fetch_object()) is not None:
                returned += int(previous.gdo_val('return_quantity'))
            if returned + quantity > dispatched:
                raise ValueError('Return exceeds dispatched quantity')
            ordered = int(line.gdo_val('order_item_quantity'))
            net = (Decimal(line.gdo_val('order_item_unit_price')) * ordered).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            net -= Decimal(line.gdo_val('order_item_discount'))
            net_credit = ReturnService.allocation(net, ordered, returned, quantity)
            tax_credit = ReturnService.allocation(line.gdo_val('order_item_tax'), ordered, returned, quantity)
            record = GDO_ShopReturn.blank({'return_request': request_key, 'return_order': str(order_id),
                                          'return_line': str(line_id), 'return_quantity': str(quantity),
                                          'return_net': str(net_credit), 'return_tax': str(tax_credit),
                                          'return_state': 'pending'}).insert()
            if owns:
                db.commit()
            return record
        except BaseException:
            if owns:
                db.rollback()
            raise
