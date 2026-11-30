from gdo.base.Util import html
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct, display_price
from gdo.table.GDT_Order import GDT_Order
from gdo.table.MethodQueryTable import MethodQueryTable
from gdo.ui.GDT_Button import GDT_Button
from gdo.ui.GDT_Link import GDT_Link
from gdo.ui.GDT_Menu import GDT_Menu


PRODUCT_COLUMNS = ('product_name', 'product_slug', 'product_price', 'product_published')


class ProductOrder(GDT_Order):
    def order_query(self, query):
        ordered = False
        for value in self.get_val() or ():
            parts = value.split()
            if len(parts) == 2 and parts[0] in PRODUCT_COLUMNS and parts[1] in ('ASC', 'DESC'):
                query.order(f'{parts[0]} {parts[1]}')
                ordered = True
        if not ordered:
            query.order('product_name ASC')
        return query.order('product_id ASC')


class manage(MethodQueryTable):
    """Staff dashboard for shop products and operations."""

    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopProduct.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in PRODUCT_COLUMNS]

    def gdo_order_default(self):
        return 'product_name ASC'

    def table_parameters(self):
        for field in super().table_parameters():
            if isinstance(field, GDT_Order):
                field = ProductOrder(self.gdo_order_name()).initial([self.gdo_order_default()])
            yield field

    def gdo_filtered(self):
        return False

    def render_product_name(self, _field, product):
        return (GDT_Link().href(href('shop', 'product_crud', f'&id={int(product.get_id())}'))
                .text_raw(product.gdo_val('product_name')).render_html())

    def render_product_slug(self, _field, product):
        return html(product.gdo_val('product_slug'))

    def render_product_price(self, _field, product):
        return f"{display_price(product.gdo_val('product_price'))} EUR"

    def gdo_execute(self):
        table = super().gdo_execute()
        if not self._raw_args.get_mode().is_html():
            return table
        top = self.menu(
            ('product_crud', 'shop_product_create'),
            ('warehouses', 'shop_list_warehouses'),
            ('coupons', 'shop_list_coupons'),
            ('staff_orders', 'shop_staff_orders'),
        )
        bottom = self.menu(
            ('warehouse_crud', 'shop_manage_warehouses'),
            ('stock_set', 'shop_manage_stock'),
            ('package_capacity_set', 'shop_manage_capacity'),
            ('coupon_crud', 'shop_manage_coupons'),
            ('coupon_effect_set', 'shop_manage_coupon_effects'),
            ('coupon_item_set', 'shop_manage_coupon_items'),
            ('coupon_entry_remove', 'shop_manage_coupon_remove'),
            ('returns', 'shop_returns'),
            ('payment_exceptions', 'shop_payment_exceptions'),
            ('return_record', 'shop_record_return'),
        )
        return GDT_Container().vertical().attr('data-shop-manage', '1').add_fields(top, table, bottom)

    @staticmethod
    def menu(*entries):
        return GDT_Menu().add_fields(*[
            GDT_Button(method).href(href('shop', method)).text(title) for method, title in entries
        ])
