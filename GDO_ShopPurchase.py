from datetime import datetime, timezone
from decimal import Decimal
from copy import deepcopy

from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_Serialize import GDT_Serialize
from gdo.core.GDT_User import GDT_User
from gdo.payment.WithOrdering import WithOrdering
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.GDT_AfterPayment import GDT_AfterPayment
from gdo.shop.PaymentExceptionService import PaymentExceptionService
from gdo.shop.ReservationService import ReservationService


class GDO_ShopPurchase(GDO, WithOrdering):
    """Server-created checkout snapshot."""

    def gdo_columns(self):
        return [GDT_User('purchase_owner').primary(),
                GDT_Object('purchase_warehouse').table(GDO_ShopWarehouse.table()),
                GDT_Object('purchase_coupon').table(GDO_ShopCoupon.table()),
                GDT_Serialize('purchase_quote').not_null()]

    def gdo_can_purchase(self, user):
        # Only the server-side acceptance transaction may open this gate.
        return bool(getattr(self, '_checkout_authorized', False) and
                    self.gdo_val('purchase_owner') == str(user.get_id()))

    def gdo_price(self, user):
        return Decimal(self.gdo_value('purchase_quote')['total'])

    def gdo_payment_title(self):
        return 'Shop order'

    def gdo_needs_shipping(self, order):
        quote = self.gdo_value('purchase_quote')
        return any(line.get('kind', 'product') == 'product' and line.get('product_type') == 'physical'
                   for line in quote['lines'])

    def gdo_payment_available(self, user, order):
        if str(user.get_id()) != self.gdo_val('purchase_owner') or self.gdo_payment_is_paused(user, order):
            return False
        try:
            value = self.gdo_value('purchase_quote')['reservation_expires']
            expiry = datetime.strptime(value, '%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            return False
        return datetime.now(timezone.utc) < expiry

    def gdo_payment_is_paused(self, user, order):
        from gdo.shop.CheckoutService import CheckoutService
        return CheckoutService.public_shop_closed(user)

    def gdo_payment_description(self, user, order):
        from gdo.shop.QuoteService import QuoteService
        quote = self.gdo_value('purchase_quote')
        self.gdo_order_items(user)  # Enforce snapshot ownership before disclosure.
        text = [QuoteService.describe(quote)]
        if quote.get('reservation_expires'):
            label = 'Stock reserved until' if self.gdo_needs_shipping(order) else 'Payment available until'
            text.append(f"{label}: {quote['reservation_expires']}")
        return '\n'.join(text)

    def gdo_order_items(self, user):
        if str(user.get_id()) != self.gdo_val('purchase_owner'):
            raise ValueError('Purchase belongs to another user')
        return deepcopy(self.gdo_value('purchase_quote')['lines'])

    def gdo_release_payment_hold(self, order):
        ReservationService.release(order)
        return True

    async def gdo_capture(self, user, order, capture_id, processor):
        from gdo.base.Application import Application
        db = Application.db()
        if not db.is_in_transaction():
            raise RuntimeError('Capture requires the payment transaction')
        if order.gdo_val('order_status') == 'cancelled':
            PaymentExceptionService.record_late_capture(order.get_id(), processor, capture_id, 'expired_hold')
            return 'needs_review'
        try:
            lines = self.gdo_order_items(user)
            items = {}
            expected_actions = []
            has_products = False
            for line in lines:
                if line.get('kind', 'product') != 'product':
                    continue
                has_products = True
                pid, quantity = int(line['product_id']), int(line['quantity'])
                action = line.get('after_paid')
                if action is not None:
                    expected_actions.append((pid, quantity, action))
                if line['product_type'] == 'physical':
                    items[pid] = items.get(pid, 0) + quantity
                elif line['product_type'] != 'digital':
                    raise ValueError('Invalid order product type')
        except (ValueError, TypeError, KeyError):
            PaymentExceptionService.record_late_capture(order.get_id(), processor, capture_id, 'invalid_snapshot')
            return 'needs_review'
        if not has_products:
            PaymentExceptionService.record_late_capture(order.get_id(), processor, capture_id, 'unsupported_fulfilment')
            return 'needs_review'
        coupon_id = self.gdo_val('purchase_coupon') or None
        db.query('SAVEPOINT shop_capture_fulfilment')
        failure = 'reservation_mismatch'
        try:
            if items:
                result = ReservationService.consume(order.get_id(), user.get_id(), self.gdo_val('purchase_warehouse'),
                                                    items, datetime.now(timezone.utc), coupon_id)
                if result == 'expired':
                    failure = 'expired_hold'
                    raise ValueError('Stock reservation expired')
                if result not in ('consumed', 'already_consumed'):
                    raise ValueError('Could not consume stock reservation')
            elif coupon_id:
                raise ValueError('Digital-only capture has an unexpected coupon')
            failure = 'unsupported_fulfilment'
            if expected_actions:
                self._execute_after_payment(order, expected_actions)
        except ValueError:
            # Undo even partially applied holds or licences before recording the
            # verified capture for manual resolution.
            db.query('ROLLBACK TO SAVEPOINT shop_capture_fulfilment')
            db.query('RELEASE SAVEPOINT shop_capture_fulfilment')
            PaymentExceptionService.record_late_capture(order.get_id(), processor, capture_id, failure)
            return 'needs_review'
        db.query('RELEASE SAVEPOINT shop_capture_fulfilment')
        return True

    @staticmethod
    def _execute_after_payment(order, expected):
        from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
        query = (GDO_ShopOrderItem.table().select().where(
            f'order_item_order={int(order.get_id())} AND order_item_after_paid IS NOT NULL')
                 .order('order_item_id ASC').for_update().nocache())
        lines = list(query.exec())
        actual = [(int(line.gdo_val('order_item_product')), int(line.gdo_val('order_item_quantity')),
                   line.gdo_value('order_item_after_paid')) for line in lines]
        if actual != expected:
            raise ValueError('After-payment actions do not match the verified order snapshot')
        for line in lines:
            GDT_AfterPayment.execute_paid(order, line)
