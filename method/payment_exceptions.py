from gdo.shop.GDO_ShopPaymentException import GDO_ShopPaymentException
from gdo.table.MethodQueryTable import MethodQueryTable


class payment_exceptions(MethodQueryTable):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopPaymentException.table()

    def gdo_table_headers(self):
        return [self.gdo_table().column(name) for name in
                ('spe_order', 'spe_processor', 'spe_capture', 'spe_reason', 'spe_created')]

    def gdo_order_default(self):
        return 'spe_created DESC'
