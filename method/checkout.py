import secrets
from datetime import datetime, timezone

from gdo.base.Application import Application
from gdo.base.Util import Strings
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.core.GDT_Enum import GDT_Enum
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_Text import GDT_Text
from gdo.form.GDT_CSRF import GDT_CSRF
from gdo.form.GDT_Hidden import GDT_Hidden
from gdo.form.GDT_Submit import GDT_Submit
from gdo.form.MethodForm import MethodForm
from gdo.message.GDT_HTML import GDT_HTML
from gdo.net.GDT_Redirect import GDT_Redirect
from gdo.shop.CheckoutService import CheckoutService
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.GDT_WarehouseSelect import GDT_WarehouseSelect
from gdo.shop.QuoteService import QuoteService


class checkout(MethodForm):
    """Review a server quote and accept it before choosing a payment provider."""

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_transactional(self):
        # The acceptance service controls one explicit transaction.
        return False

    def gdo_create_form(self, form):
        if Application.IS_HTTP:
            form.add_field(GDT_CSRF())
        form.add_fields(GDT_String('billing_name').maxlen(160).not_null(),
                        GDT_Text('billing_address').maxlen(2000).not_null(),
                        GDT_String('billing_country').maxlen(2).ascii().not_null(),
                        GDT_String('shipping_country').maxlen(2).ascii(),
                        GDT_Enum('customer_type').choices({'private': 'private', 'company': 'company'})
                        .initial('private').not_null(),
                        GDT_Text('shipping_address').maxlen(2000),
                        GDT_String('coupon').maxlen(64).ascii(),
                        GDT_WarehouseSelect('warehouse'),
                        GDT_Hidden('fingerprint').initial(''),
                        GDT_Hidden('request_key').initial(secrets.token_urlsafe(24)))
        form.actions().add_field(GDT_Submit('preview').text('shop_checkout_preview').calling(self.preview).default_button())
        form.actions().add_field(GDT_Submit('accept').text('shop_checkout_accept').calling(self.accept))

    def _details(self):
        return {'billing_name': self.param_val('billing_name'),
                'billing_address': self.param_val('billing_address'),
                'billing_country': self.param_val('billing_country'),
                'shipping_country': self.param_val('shipping_country'),
                'customer_type': self.param_val('customer_type'),
                'shipping_address': self.param_val('shipping_address'),
                'coupon': self.param_val('coupon') or None}

    def preview(self):
        try:
            warehouse_id = int(warehouse) if (warehouse := self.param_val('warehouse')) else None
            cart = GDO_ShopCart.blank({'cart_owner': str(self._env_user.get_id())})
            quote = CheckoutService.calculate(cart, self._env_user, self._details(), datetime.now(timezone.utc))
            self.parameter('fingerprint').val(QuoteService.fingerprint(quote, warehouse_id))
            lines = [QuoteService.describe(quote)]
            context = quote['tax_context']
            if context.get('shipping_address'):
                if warehouse_id is None:
                    raise ValueError('A warehouse is required for physical products')
                lines.append(f"Deliver to: {context['shipping_address']} ({context['shipping_country']})")
            if context.get('billing_name') and context.get('billing_address'):
                lines.append(f"Bill to: {context['billing_name']}, {context['billing_address']}")
            lines.append(f"Billing country: {context['billing_country']}; customer type: {context['customer_type']}")
            if context.get('shipping_address'):
                lines.append('Preview only. Accepting reserves stock before payment.')
            lines.append('Your cart stays unchanged after ordering; a new checkout can create another order.')
            self._quote_summary = '\n'.join(lines)
        except (ValueError, TypeError):
            return self.err('shop_checkout_unavailable')
        return self.render_page()

    def accept(self):
        try:
            warehouse_id = int(warehouse) if (warehouse := self.param_val('warehouse')) else None
            order = CheckoutService.accept(self._env_user, warehouse_id, self._details(),
                                           self.param_val('fingerprint'), self.param_val('request_key'),
                                           datetime.now(timezone.utc))
        except (ValueError, TypeError):
            return self.err('shop_checkout_unavailable')
        return GDT_Redirect().href(href('shop', 'order', positional=(order.get_id(),)))

    def render_page(self):
        form = self.get_form()
        if not hasattr(self, '_quote_summary'):
            return form
        summary = Strings.html(self._quote_summary)
        return GDT_Container().vertical().add_fields(GDT_HTML().html(f'<pre>{summary}</pre>'), form)
