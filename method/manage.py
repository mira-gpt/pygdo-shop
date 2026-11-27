from gdo.base.Method import Method
from gdo.base.util.href import href
from gdo.core.GDT_Container import GDT_Container
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.ui.GDT_Link import GDT_Link


class manage(Method):
    """Staff product list and links to the product editor."""

    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_execute(self):
        result = (GDO_ShopProduct.table().select().order('product_name ASC, product_id ASC')
                  .nocache().exec())
        panel = GDT_Container().vertical()
        panel.add_field(GDT_Link().href(href('shop', 'product_crud')).text('shop_product_create'))
        while (product := result.fetch_object()) is not None:
            product_id = int(product.get_id())
            label = f"{product.gdo_val('product_name')} — {product.gdo_val('product_slug')} — {product.gdo_val('product_price')} EUR"
            panel.add_field(GDT_Link().href(href('shop', 'product_crud', f'&id={product_id}')).text_raw(label))
        for method, title in [('warehouse_crud', 'shop_manage_warehouses'),
                              ('warehouses', 'shop_list_warehouses'),
                              ('stock_set', 'shop_manage_stock'),
                              ('package_capacity_set', 'shop_manage_capacity'),
                              ('coupon_crud', 'shop_manage_coupons'),
                              ('coupons', 'shop_list_coupons'),
                              ('coupon_effect_set', 'shop_manage_coupon_effects'),
                              ('coupon_item_set', 'shop_manage_coupon_items'),
                              ('coupon_entry_remove', 'shop_manage_coupon_remove'),
                              ('staff_orders', 'shop_staff_orders'), ('returns', 'shop_returns'),
                              ('payment_exceptions', 'shop_payment_exceptions'),
                              ('return_record', 'shop_record_return')]:
            panel.add_field(GDT_Link().href(href('shop', method)).text(title))
        return panel
