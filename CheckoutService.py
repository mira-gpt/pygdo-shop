import hmac
import json
import re
from datetime import timedelta

from gdo.base.Application import Application
from gdo.billing.InvoiceService import InvoiceService
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdo.shop.GDT_AfterPayment import GDT_AfterPayment
from gdo.shop.QuoteService import QuoteService
from gdo.shop.CouponService import CouponService
from gdo.shop.ReservationService import ReservationService
from gdo.shop.StockService import StockService
from gdo.shop.module_shop import module_shop
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.tax.TaxApi import TaxApi


class CheckoutService:
    """Internal checkout transaction; no provider request is made here."""

    @staticmethod
    def calculate(cart, user, details, now, lock=False):
        now = StockService._utc(now)
        config = module_shop.instance()
        registration = config.get_config_val('shop_seller_registration')
        if not registration:
            raise ValueError('Seller registration is not configured')
        billing = str(details.get('billing_country') or '').upper()
        shipping = str(details.get('shipping_country') or '').upper() or None
        customer_type = details.get('customer_type')
        address = details.get('shipping_address')
        if customer_type not in ('private', 'company'):
            raise ValueError('Customer type is required')
        lines = cart.gdo_order_items(user, lock=lock)
        coupon = CouponService.prepare(details['coupon'], now, lock=lock) if details.get('coupon') else None
        if coupon:
            lines.extend(coupon['rewards'])
        physical = any(line['product_type'] == 'physical' for line in lines)
        for line in lines:
            line['after_paid'] = GDT_AfterPayment.prepare(line.get('after_paid'), line['quantity'])
        if physical and (not shipping or not isinstance(address, str) or not address.strip() or len(address) > 2000):
            raise ValueError('A shipping country and address are required')
        if physical and (recipient := details.get('shipping_name')):
            if not isinstance(recipient, str) or not recipient.strip() or len(recipient) > 160:
                raise ValueError('Invalid shipping recipient')
            address = f'{recipient.strip()}\n{address.strip()}'
        context = {'seller_country': 'DE', 'seller_registration': registration,
                   'billing_country': billing, 'shipping_country': shipping,
                   'customer_type': customer_type, 'tax_date': now.date().isoformat(),
                   'verified_tax_id': False, 'shipping_address': address.strip() if physical else None}
        context['billing_name'] = details.get('billing_name')
        context['billing_address'] = details.get('billing_address')
        charges = []
        if physical:
            for code in ('shipping', 'packaging'):
                amount = config.get_config_val('shop_' + code + '_amount')
                category = config.get_config_val('shop_' + code + '_tax_category')
                if amount is None or not category:
                    raise ValueError('Shipping and packaging charges must be configured')
                charges.append({'charge_code': code, 'name': code.title(), 'quantity': 1,
                                'unit_price': amount, 'tax_category': category, 'product_type': 'physical'})
        quote = QuoteService.calculate(lines, context, TaxApi.stored_rules(lock=lock),
                                       effects=coupon['effects'] if coupon else (), charges=charges)
        quote['coupon'] = {'id': coupon['id'], 'code': coupon['code'], 'effects': coupon['effects']} if coupon else None
        return quote

    @staticmethod
    def accept(user, warehouse_id, details, fingerprint, request_key, now):
        """Recalculate and atomically create an order and stock holds.

        Request keys are owner-scoped; a retry returns the original order.
        Only physical lines require stock holds.
        """
        owner_id = int(user.get_id())
        warehouse_id = int(warehouse_id) if warehouse_id is not None else None
        now = StockService._utc(now)
        if (owner_id <= 0 or (warehouse_id is not None and warehouse_id <= 0) or not isinstance(fingerprint, str) or
                not re.fullmatch(r'[0-9a-f]{64}', fingerprint) or not isinstance(request_key, str) or
                not re.fullmatch(r'[A-Za-z0-9_-]{16,64}', request_key, flags=re.ASCII)):
            raise ValueError('Invalid checkout request')
        db = Application.db()
        if db.is_in_transaction():
            raise RuntimeError('Checkout requires its own transaction')
        db.begin()
        try:
            cart = (GDO_ShopCart.table().select().where(f'cart_owner={owner_id}')
                    .for_update().first().nocache().exec().fetch_object())
            if not cart:
                raise ValueError('Cart not found')
            requests = GDO_ShopCheckout.table()
            existing = (requests.select().where(f'checkout_owner={owner_id} AND '
                        f'checkout_key={requests.quote(request_key)}').for_update()
                        .first().nocache().exec().fetch_object())
            if existing:
                if not hmac.compare_digest(existing.gdo_val('checkout_fingerprint'), fingerprint):
                    raise ValueError('Checkout key belongs to another quote')
                order = (GDO_Order.table().select().where(f"order_id={int(existing.gdo_val('checkout_order'))} "
                         f'AND order_user={owner_id}').first().nocache().exec().fetch_object())
                if not order:
                    raise ValueError('Prior order not found')
                db.commit()
                return order
            quote = CheckoutService.calculate(cart, user, details, now, lock=True)
            if not hmac.compare_digest(QuoteService.fingerprint(quote, warehouse_id), fingerprint):
                raise ValueError('The quote changed; review it again')
            invoice = CheckoutService.invoice_snapshot(quote)
            items = {}
            for line in quote['lines']:
                if line['kind'] != 'product':
                    continue
                if line['product_type'] == 'physical':
                    product_id = int(line['product_id'])
                    items[product_id] = items.get(product_id, 0) + int(line['quantity'])
            if not items and quote['coupon']:
                raise ValueError('Digital-only checkout does not support coupons yet')
            if items:
                if warehouse_id is None:
                    raise ValueError('A warehouse is required for physical products')
                warehouse = (GDO_ShopWarehouse.table().select().where(f'warehouse_id={warehouse_id}')
                             .for_update().first().nocache().exec().fetch_object())
                if not warehouse or warehouse.gdo_val('warehouse_active') != '1':
                    raise ValueError('Warehouse is unavailable')
            expires = now + timedelta(minutes=15)
            quote['reservation_expires'] = expires.strftime('%Y-%m-%d %H:%M:%S UTC')
            purchase = GDO_ShopPurchase.blank({'purchase_owner': str(owner_id),
                                               'purchase_warehouse': str(warehouse_id) if items else None,
                                               'purchase_coupon': str(quote['coupon']['id']) if quote['coupon'] else None,
                                               'purchase_quote': json.dumps(quote, ensure_ascii=False)})
            purchase._checkout_authorized = True
            try:
                order = GDO_Order.create_for(purchase, user)
            finally:
                purchase._checkout_authorized = False
            for line in quote['lines']:
                if line['kind'] != 'product':
                    continue
                GDO_ShopOrderItem.blank({
                    'order_item_order': str(order.get_id()), 'order_item_product': str(line['product_id']),
                    'order_item_name': line['name'], 'order_item_quantity': str(line['quantity']),
                    'order_item_cancelled': '0', 'order_item_unit_price': line['unit_price'],
                    'order_item_discount': line['discount'], 'order_item_tax': line['tax'],
                    'order_item_shipping': '1' if line['product_type'] == 'physical' else '0',
                    'order_item_after_paid': json.dumps(line['after_paid']) if line.get('after_paid') else None,
                    'order_item_weight': line.get('weight'), 'order_item_weight_unit': line.get('weight_unit'),
                    'order_item_tax_rule': json.dumps(line['tax_rule'], ensure_ascii=False),
                }).insert()
            if items:
                ReservationService.reserve(order.get_id(), owner_id, warehouse_id, items, now, expires,
                                           quote['coupon']['id'] if quote['coupon'] else None)
            GDO_ShopCheckout.blank({'checkout_owner': str(owner_id), 'checkout_key': request_key,
                                    'checkout_fingerprint': fingerprint, 'checkout_order': str(order.get_id())}).insert()
            InvoiceService.issue(owner_id, f'shop:{order.get_id()}', invoice)
            db.commit()
            return order
        except BaseException:
            db.rollback()
            raise

    @staticmethod
    def invoice_snapshot(quote):
        context = quote['tax_context']
        recipient = InvoiceService.identity(context['billing_name'], context['billing_address'])
        return {
            'issuer': {**InvoiceService.issuer(), 'registration': context['seller_registration'],
                       'country': context['seller_country']},
            'recipient': {**recipient, 'country': context['billing_country']},
            'lines': [{key: line[key] for key in ('name', 'quantity', 'unit_price', 'discount', 'tax', 'total')}
                      for line in quote['lines']],
            **{key: quote[key] for key in ('currency', 'subtotal', 'discount', 'tax', 'total')},
        }
