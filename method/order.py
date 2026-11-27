from gdo.base.Method import Method
from gdo.core.GDT_UInt import GDT_UInt
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdo.shop.PackingService import PackingService


class order(Method):
    """Show the authenticated customer's immutable checkout snapshot."""

    def gdo_needs_authentication(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_UInt('id').min(1).not_null().positional()]

    def gdo_execute(self):
        owner = int(self._env_user.get_id())
        order_id = int(self.param_val('id'))
        if owner <= 0 or order_id <= 0:
            return self.err('shop_order_unavailable')
        checkout = GDO_ShopCheckout.table().gdo_table_name()
        row = (GDO_Order.table().select().where(
            f'order_id={order_id} AND order_user={owner} AND order_id IN '
            f'(SELECT checkout_order FROM {checkout} WHERE checkout_owner={owner})')
            .first().nocache().exec().fetch_object())
        if not row:
            return self.err('shop_order_unavailable')
        try:
            purchase = row.get_item()
            if not isinstance(purchase, GDO_ShopPurchase):
                raise ValueError('Not a shop order')
            description = purchase.gdo_payment_description(self._env_user, row)
            context = purchase.gdo_value('purchase_quote')['tax_context']
            if context.get('shipping_address'):
                description += f"\nDeliver to: {context['shipping_address']} ({context['shipping_country']})"
            shipped, required = PackingService.shipment_progress(order_id)
            if required:
                description += f'\nShipped: {shipped}/{required}'
        except (ValueError, TypeError, KeyError):
            return self.err('shop_order_unavailable')
        return self.reply('%s', (f"Order {order_id}: {row.gdo_val('order_status')}\n{description}",))
