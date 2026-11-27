from datetime import datetime, timezone

from gdo.base.Method import Method
from gdo.core.GDT_Enum import GDT_Enum
from gdo.core.GDT_String import GDT_String
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.QuoteService import QuoteService
from gdo.shop.module_shop import module_shop
from gdo.tax.TaxApi import TaxApi, UnsupportedTax


class quote(Method):
    """Preview server-configured charges and taxes; this is not an accepted order."""

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('billing_country').maxlen(2).ascii().not_null().positional(),
                GDT_String('shipping_country').maxlen(2).ascii().positional(),
                GDT_Enum('customer_type').choices({'private': 'private', 'company': 'company'}).initial('private')]

    def gdo_execute(self):
        registration = module_shop.instance().get_config_val('shop_seller_registration')
        if not registration:
            return self.err('shop_quote_unconfigured')
        owner = str(self._env_user.get_id())
        cart = GDO_ShopCart.blank({'cart_owner': owner})
        context = {'seller_country': 'DE', 'seller_registration': registration,
                   'billing_country': (self.param_val('billing_country') or '').upper(),
                   'shipping_country': (self.param_val('shipping_country') or '').upper() or None,
                   'customer_type': self.param_val('customer_type') or 'private',
                   'tax_date': datetime.now(timezone.utc).date().isoformat(),
                   'verified_tax_id': False}
        try:
            items = cart.gdo_order_items(self._env_user)
            charges = []
            if any(item['product_type'] == 'physical' for item in items):
                config = module_shop.instance()
                for code in ('shipping', 'packaging'):
                    amount = config.get_config_val('shop_' + code + '_amount')
                    category = config.get_config_val('shop_' + code + '_tax_category')
                    if amount is None or not category:
                        return self.err('shop_quote_charges_unconfigured')
                    charges.append({'charge_code': code, 'name': code.title(), 'quantity': 1,
                                    'unit_price': amount, 'tax_category': category, 'product_type': 'physical'})
            result = QuoteService.calculate(items, context, TaxApi.stored_rules(), charges=charges)
        except (ValueError, UnsupportedTax):
            return self.err('shop_quote_unavailable')
        lines = [self.t('shop_quote_row', (line['name'], line['quantity'], line['net'], line['tax']))
                 for line in result['lines']]
        lines.append(self.t('shop_quote_total', (result['subtotal'], result['tax'], result['total'])))
        return self.reply('%s', ('\n'.join(lines),))
