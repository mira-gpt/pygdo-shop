from gdo.base.Application import Application
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopPaymentException import GDO_ShopPaymentException


class PaymentExceptionService:
    @staticmethod
    def record_late_capture(order_id, processor, capture_id, reason='expired_hold'):
        """Record only a capture already verified by the trusted payment provider."""
        order_id = int(order_id)
        if (order_id <= 0 or not isinstance(processor, str) or not isinstance(capture_id, str)
                or not processor or not capture_id or len(processor) > 64 or len(capture_id) > 64
                or not processor.isascii() or not capture_id.isascii() or
                reason not in ('expired_hold', 'reservation_mismatch', 'unsupported_fulfilment', 'invalid_snapshot')):
            raise ValueError('Invalid verified capture')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            order = (GDO_Order.table().select().where(f'order_id={order_id}')
                     .for_update().first().nocache().exec().fetch_object())
            if not order or order.gdo_val('order_status') not in ('pending', 'cancelled', 'needs_review'):
                raise ValueError('Order cannot be marked for review')
            exceptions = GDO_ShopPaymentException.table()
            where = f'spe_processor={exceptions.quote(processor)} AND spe_capture={exceptions.quote(capture_id)}'
            existing = exceptions.select().where(where).for_update().first().nocache().exec().fetch_object()
            if existing:
                if int(existing.gdo_val('spe_order')) != order_id:
                    raise ValueError('Capture belongs to another order')
                if owns:
                    db.commit()
                return False
            GDO_ShopPaymentException.blank({'spe_processor': processor, 'spe_capture': capture_id,
                                            'spe_order': str(order_id), 'spe_reason': reason}).insert()
            order.save_val('order_status', 'needs_review')
            if owns:
                db.commit()
            return True
        except BaseException:
            if owns:
                db.rollback()
            raise
