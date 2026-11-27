from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Decimal import GDT_Decimal
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount


class GDO_ShopPackage(GDO):
    def gdo_columns(self):
        return [GDT_AutoInc('package_id'),
                GDT_String('package_request').maxlen(64).ascii().case_s().not_null().unique(),
                GDT_Object('package_order').table(GDO_Order.table()).not_null(),
                GDT_Object('package_product').table(GDO_ShopProduct.table()).not_null(),
                GDT_Object('package_warehouse').table(GDO_ShopWarehouse.table()).not_null(),
                GDT_String('package_name').maxlen(255).not_null(),
                GDT_MoneyAmount('package_cost').min(0),
                GDT_Decimal('package_width').digits(9, 3).min(0),
                GDT_Decimal('package_depth').digits(9, 3).min(0),
                GDT_Decimal('package_height').digits(9, 3).min(0),
                GDT_String('package_dimension_unit').maxlen(16),
                GDT_Decimal('package_empty_weight').digits(9, 3).min(0),
                GDT_Decimal('package_weight').digits(9, 3).min(0),
                GDT_String('package_weight_unit').maxlen(16),
                GDT_String('package_status').maxlen(16).not_null().initial('draft')]
