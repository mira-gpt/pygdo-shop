from copy import deepcopy
import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from gdo.tax.TaxApi import TaxApi, UnsupportedTax
from gdo.shop.CouponService import CouponService


class QuoteService:
    """Calculate a provisional EUR quote from server-supplied lines and rules.

    This is not an order and must never be trusted as client-submitted pricing.
    A caller must re-read prices and rules when accepting an order.
    """

    @staticmethod
    def describe(quote):
        """Plain-text customer breakdown of the calculated or saved quote."""
        lines = [f"{line['name']} × {line['quantity']} at {line['unit_price']} EUR: net {line['net']} EUR, "
                 f"discount {line['discount']} EUR, tax {line['tax']} EUR, total {line['total']} EUR"
                 for line in quote['lines']]
        lines.append(f"Subtotal: {quote['subtotal']} EUR; discount: {quote['discount']} EUR; "
                     f"tax: {quote['tax']} EUR; total: {quote['total']} EUR")
        return '\n'.join(lines)

    @staticmethod
    def fingerprint(quote, warehouse_id):
        """Identify a server-generated quote and warehouse; this is not authorization."""
        warehouse_id = int(warehouse_id) if warehouse_id is not None else None
        if warehouse_id is not None and warehouse_id <= 0:
            raise ValueError('Invalid warehouse')
        payload = json.dumps({'quote': quote, 'warehouse_id': warehouse_id}, sort_keys=True,
                             separators=(',', ':'), ensure_ascii=False, allow_nan=False)
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    @staticmethod
    def calculate(lines, context, rules, effects=(), charges=()):
        if not lines:
            raise ValueError('Cannot quote an empty cart')
        cents = Decimal('0.01')
        quoted = []
        subtotal = tax_total = Decimal('0.00')
        entries = [(line, False) for line in lines] + [(line, True) for line in charges]
        seen_charges = set()
        for line, is_charge in entries:
            try:
                product_id = 0 if is_charge else int(line['product_id'])
                quantity = line['quantity']
                unit_price = Decimal(str(line['unit_price']))
                category = line['tax_category']
                product_type = line['product_type']
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError('Invalid quote line') from exc
            if ((not is_charge and product_id <= 0) or type(quantity) is not int or quantity <= 0 or
                    not unit_price.is_finite() or unit_price < 0 or not category or
                    product_type not in ('physical', 'digital') or not line.get('name')):
                raise ValueError('Invalid quote line')
            if is_charge:
                code = line.get('charge_code')
                if code not in ('shipping', 'packaging') or code in seen_charges or quantity != 1:
                    raise ValueError('Invalid checkout charge')
                seen_charges.add(code)
            line_context = dict(context, product_category=category, product_type=product_type)
            rule = TaxApi.select_rule(line_context, rules)
            if not rule.get('id'):
                raise UnsupportedTax('A persisted rule version is required')
            net = (unit_price * quantity).quantize(cents, rounding=ROUND_HALF_UP)
            quoted.append({'product_id': product_id, 'name': str(line['name']), 'quantity': quantity,
                           'kind': 'charge' if is_charge else 'product',
                           'charge_code': line.get('charge_code') if is_charge else None,
                           'discountable': line.get('discountable', True),
                           'coupon_reward': line.get('coupon_reward', False),
                           'unit_price': str(unit_price), 'tax_category': category,
                           'product_type': product_type, 'weight': line.get('weight'),
                           'weight_unit': line.get('weight_unit'), 'net': str(net), 'tax_rule': deepcopy(rule)})
            if not is_charge and line.get('after_paid') is not None:
                quoted[-1]['after_paid'] = deepcopy(line['after_paid'])
        discounts = CouponService.discounts(quoted, effects)
        discount_total = Decimal('0.00')
        for line, discount in zip(quoted, discounts):
            net = Decimal(line['net'])
            taxable = net - discount
            tax = TaxApi.calc_tax(taxable, line['tax_rule']['rate']).quantize(cents, rounding=ROUND_HALF_UP)
            line.update(discount=str(discount), taxable=str(taxable), tax=str(tax), total=str(taxable + tax))
            subtotal += net
            discount_total += discount
            tax_total += tax
        return {'currency': 'EUR', 'rounding': 'line-half-up', 'tax_context': deepcopy(context),
                'lines': quoted, 'subtotal': str(subtotal), 'tax': str(tax_total),
                'discount': str(discount_total), 'total': str(subtotal - discount_total + tax_total)}
