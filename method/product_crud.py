from gdo.form.MethodCrud import MethodCrud
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.SlugService import SlugService


class product_crud(MethodCrud):
    """Staff-only product creation and editing; historic products are not deleted."""

    def gdo_user_permission(self):
        return 'staff'

    def gdo_method_hidden(self):
        return True

    def gdo_table(self):
        return GDO_ShopProduct.table()

    def feature_delete(self):
        return False

    def on_create(self):
        try:
            item = SlugService.create(self.form_values())
        except ValueError:
            return self.err('shop_invalid_slug')
        self.msg('msg_crud_created', (item.render_class_name(), item.render_name()))
        return self.get_form()

    def gdo_form_fields(self, gdo):
        names = ['product_name', 'product_description', 'product_long_description',
                 'product_image', 'product_price', 'product_old_price', 'product_cost', 'product_tax_category',
                 'product_published', 'product_show_as_new', 'product_catalogue', 'product_packaging',
                 'product_needs_shipping', 'prod_after_paid', 'product_width', 'product_depth', 'product_height',
                 'product_dimension_unit', 'product_weight', 'product_weight_unit']
        # A product's slug is fixed at creation.
        if not self.crud_gdo():
            names.insert(0, 'product_slug')
        return [gdo.column(name) for name in names]
