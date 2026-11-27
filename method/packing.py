import secrets
from datetime import datetime, timezone

from gdo.base.Application import Application
from gdo.base.Util import Strings
from gdo.core.GDT_Container import GDT_Container
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.core.GDT_Select import GDT_Select
from gdo.form.GDT_CSRF import GDT_CSRF
from gdo.form.GDT_Hidden import GDT_Hidden
from gdo.form.GDT_Submit import GDT_Submit
from gdo.form.MethodForm import MethodForm
from gdo.message.GDT_HTML import GDT_HTML
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
from gdo.shop.PackingService import PackingService
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase


class packing(MethodForm):
    """Web-only packing form; services recheck order and parcel membership."""

    @classmethod
    def gdo_trigger(cls):
        return ''

    def gdo_user_permission(self):
        return 'staff'

    def gdo_parameters(self):
        return [GDT_Object('order').table(GDO_Order.table()).not_null().positional()]

    def gdo_create_form(self, form):
        if Application.IS_HTTP:
            form.add_field(GDT_CSRF())
        order_parameter = getattr(self, '_parameters', {}).get('order')
        order = order_parameter.get_value() if order_parameter else None
        options = PackingService.package_options(order, datetime.now(timezone.utc)) if order else {}
        options = {key: Strings.html(label) for key, label in options.items()}
        form.add_fields(GDT_Select('package_product').choices(options),
                        GDT_Object('package').table(GDO_ShopPackage.table()),
                        GDT_Object('line').table(GDO_ShopOrderItem.table()),
                        GDT_UInt('quantity').min(1).initial('1'),
                        GDT_Hidden('request_key').initial(secrets.token_urlsafe(24)))
        for name, handler in (('shop_pack_create', self.create_package), ('shop_pack_assign', self.assign),
                              ('shop_pack_unassign', self.unassign), ('shop_pack_dispatch', self.dispatch),
                              ('shop_pack_cancel', self.cancel)):
            form.actions().add_field(GDT_Submit(name).text(name).calling(handler))

    def render_page(self):
        order = self.param_value('order')
        try:
            purchase = order.get_item()
            if not isinstance(purchase, GDO_ShopPurchase):
                raise ValueError('Not a shop order')
            address = purchase.gdo_value('purchase_quote')['tax_context']['shipping_address']
            if not isinstance(address, str) or not address.strip():
                raise ValueError('Missing delivery address')
        except (KeyError, TypeError, ValueError):
            return self.err('shop_packing_failed')
        summary = Strings.html(f'Deliver to:\n{address}\n\n{self.summary(int(order.get_id()))}')
        return GDT_Container().vertical().add_fields(GDT_HTML().html(f'<pre>{summary}</pre>'), self.get_form())

    @staticmethod
    def summary(order_id):
        """Display parcel contents and remaining quantities without modifying them."""
        order_id = int(order_id)
        lines = (GDO_ShopOrderItem.table().select().where(f'order_item_order={order_id}')
                 .order('order_item_id ASC').nocache().exec())
        output = []
        while (line := lines.fetch_object()) is not None:
            line_id = int(line.get_id())
            assignments = (GDO_ShopPackageItem.table().select().where(f'pi_order_item={line_id}')
                           .nocache().exec())
            packed = dispatched = 0
            while (assignment := assignments.fetch_object()) is not None:
                parcel_id = int(assignment.gdo_val('pi_package'))
                parcel = (GDO_ShopPackage.table().select().where(f'package_id={parcel_id} AND package_order={order_id}')
                          .first().nocache().exec().fetch_object())
                if not parcel:
                    raise ValueError('Invalid parcel assignment')
                quantity = int(assignment.gdo_val('pi_quantity'))
                state = parcel.gdo_val('package_status')
                if state in ('draft', 'packed'):
                    packed += quantity
                elif state == 'dispatched':
                    dispatched += quantity
                else:
                    raise ValueError('Unknown parcel state')
            remaining = PackingService.remaining(int(line.gdo_val('order_item_quantity')),
                          int(line.gdo_val('order_item_cancelled') or 0), dispatched, packed,
                          line.gdo_val('order_item_shipping') == '1')
            output.append(f"Line {line_id}: {line.gdo_val('order_item_name')} — "
                          f'packed {packed}, dispatched {dispatched}, left to pack {remaining}')
        parcels = (GDO_ShopPackage.table().select().where(f'package_order={order_id}')
                   .order('package_id ASC').nocache().exec())
        while (parcel := parcels.fetch_object()) is not None:
            state = parcel.gdo_val('package_status')
            cost = parcel.gdo_val('package_cost')
            cost_label = 'box returned; recorded cost' if state == 'cancelled' else 'box cost'
            output.append(f"Parcel {parcel.get_id()}: {parcel.gdo_val('package_name')} — "
                          f"{state}, "
                          f"weight {parcel.gdo_val('package_weight') or '?'} {parcel.gdo_val('package_weight_unit') or ''}, "
                          f"{cost_label} {cost if cost is not None else '?'} EUR")
        return '\n'.join(output) or 'No order lines or parcels.'

    def _selected(self, key, label):
        value = self.param_value(key, False)
        if not value:
            raise ValueError(f'{label} is required')
        return value

    def _ensure_package_order(self, package):
        if int(package.gdo_val('package_order')) != int(self.param_value('order').get_id()):
            raise ValueError('Parcel belongs to another order')

    def create_package(self):
        try:
            product_id = self.param_val('package_product', False)
            if not product_id:
                raise ValueError('Packaging product is required')
            PackingService.create_package(self.param_value('order').get_id(),
                                          int(product_id),
                                          self.param_val('request_key'), datetime.now(timezone.utc))
        except ValueError:
            return self.err('shop_packing_failed')
        # A successful submission ends this action; the next click needs a
        # fresh key, while a retry of the original POST keeps its old key.
        self.parameter('request_key').val(secrets.token_urlsafe(24))
        self.msg('shop_packing_updated')
        return self.render_page()

    def assign(self):
        try:
            package = self._selected('package', 'Parcel')
            self._ensure_package_order(package)
            PackingService.assign_order_line(package.get_id(), self._selected('line', 'Order line').get_id(),
                                             int(self.param_val('quantity') or 1))
        except ValueError:
            return self.err('shop_packing_failed')
        self.msg('shop_packing_updated')
        return self.render_page()

    def unassign(self):
        try:
            package = self._selected('package', 'Parcel')
            self._ensure_package_order(package)
            PackingService.unassign_order_line(package.get_id(), self._selected('line', 'Order line').get_id(),
                                               int(self.param_val('quantity') or 1))
        except ValueError:
            return self.err('shop_packing_failed')
        self.msg('shop_packing_updated')
        return self.render_page()

    def dispatch(self):
        try:
            package = self._selected('package', 'Parcel')
            self._ensure_package_order(package)
            PackingService.dispatch(package.get_id())
        except ValueError:
            return self.err('shop_packing_failed')
        self.msg('shop_packing_updated')
        return self.render_page()

    def cancel(self):
        try:
            package = self._selected('package', 'Parcel')
            self._ensure_package_order(package)
            PackingService.cancel_empty_package(package.get_id(), datetime.now(timezone.utc))
        except ValueError:
            return self.err('shop_packing_failed')
        self.msg('shop_packing_updated')
        return self.render_page()
