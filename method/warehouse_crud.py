from gdo.form.MethodCrud import MethodCrud
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class warehouse_crud(MethodCrud):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_method_hidden(self):
        return True

    def gdo_table(self):
        return GDO_ShopWarehouse.table()

    def feature_delete(self):
        return False

    def gdo_form_fields(self, gdo):
        # Renaming is safe; deactivation policy for outstanding orders and
        # reservations is not settled, so status is fixed after creation.
        return [gdo.column('warehouse_name')]
