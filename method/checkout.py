import secrets
from datetime import datetime, timezone

from gdo.address.GDO_Address import GDO_Address
from gdo.address.GDT_AddressSelect import GDT_AddressSelect
from gdo.base.Application import Application
from gdo.base.Util import Strings
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.core.GDT_Enum import GDT_Enum
from gdo.core.GDT_String import GDT_String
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
from gdo.ui.GDT_Link import GDT_Link


class checkout(MethodForm):
    """Review a server quote and accept it before choosing a payment provider."""

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_transactional(self):
        # The acceptance service controls one explicit transaction.
        return False

    def gdo_execute(self):
        if CheckoutService.public_shop_closed(self._env_user):
            return self.reply('shop_coming_soon')
        return super().gdo_execute()

    def gdo_create_form(self, form):
        if Application.IS_HTTP:
            form.add_field(GDT_CSRF())
        if CheckoutService.checkout_environment(self._env_user) != 'sandbox':
            form.add_fields(GDT_AddressSelect('billing_address_id', self._env_user).not_null(),
                            GDT_AddressSelect('shipping_address_id', self._env_user),
                            GDT_Enum('customer_type').choices({'private': 'private', 'company': 'company'})
                            .initial('private').not_null(),
                            GDT_String('coupon').maxlen(64).ascii(),
                            GDT_WarehouseSelect('warehouse'))
        form.add_fields(GDT_Hidden('fingerprint').initial(''),
                        GDT_Hidden('request_key').initial(secrets.token_urlsafe(24)))
        form.actions().add_field(GDT_Submit('preview').text('shop_checkout_preview').calling(self.preview).default_button())
        form.actions().add_field(GDT_Submit('accept').text('shop_checkout_accept').calling(self.accept))

    def _details(self):
        if CheckoutService.checkout_environment(self._env_user) == 'sandbox':
            return {'billing_country': 'DE', 'customer_type': 'private'}
        billing = self._postal_address(self.param_val('billing_address_id'))
        shipping_id = self.param_val('shipping_address_id')
        shipping = self._postal_address(shipping_id) if shipping_id else None
        return {'billing_name': billing['name'], 'billing_address': billing['address'],
                'billing_country': billing['country'], 'shipping_country': shipping['country'] if shipping else None,
                'customer_type': self.param_val('customer_type'),
                'shipping_name': shipping['name'] if shipping else None,
                'shipping_address': shipping['address'] if shipping else None,
                'coupon': self.param_val('coupon') or None}

    def _postal_address(self, address_id):
        address = GDO_Address.for_owner(self._env_user, address_id)
        if not address:
            raise ValueError('Saved address unavailable')
        return address.postal_snapshot()

    def preview(self):
        try:
            warehouse_id = self._warehouse()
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
            elif quote.get('coupon') and quote['total'] == '0.00':
                self.get_form().actions().get_field('accept').text('shop_checkout_gift_accept')
                lines.append('Confirming redeems the coupon immediately. No payment is needed.')
            lines.append('Your cart stays unchanged after ordering; a new checkout can create another order.')
            self._quote_summary = '\n'.join(lines)
        except (ValueError, TypeError):
            return self.err('shop_checkout_unavailable')
        return self.render_page()

    def accept(self):
        try:
            warehouse_id = self._warehouse()
            order = CheckoutService.accept(self._env_user, warehouse_id, self._details(),
                                           self.param_val('fingerprint'), self.param_val('request_key'),
                                           datetime.now(timezone.utc))
        except (ValueError, TypeError):
            return self.err('shop_checkout_unavailable')
        return GDT_Redirect().href(href('shop', 'order', positional=(order.get_id(),)))

    def _warehouse(self):
        if CheckoutService.checkout_environment(self._env_user) == 'sandbox':
            return None
        return int(value) if (value := self.param_val('warehouse')) else None

    def render_page(self):
        form = self.get_form()
        page = GDT_Container().vertical()
        sandbox = CheckoutService.checkout_environment(getattr(self, '_env_user', None)) == 'sandbox'
        if sandbox:
            page.add_field(GDT_HTML().text('shop_sandbox_checkout_notice'))
        if hasattr(self, '_quote_summary'):
            summary = Strings.html(self._quote_summary)
            page.add_field(GDT_HTML().html(f'<pre>{summary}</pre>'))
        if not sandbox:
            page.add_field(GDT_Link().href(href('address', 'book')).text('shop_checkout_address_book'))
        return page.add_field(form)
