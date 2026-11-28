from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_Text import GDT_Text
from gdo.core.GDT_Decimal import GDT_Decimal
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.file.GDT_File import GDT_File


class GDO_ShopProduct(GDO):
    def gdo_columns(self):
        return [
            GDT_AutoInc('product_id'),
            GDT_String('product_slug').maxlen(120).not_null().unique(),
            GDT_String('product_name').maxlen(255).not_null(),
            GDT_Text('product_description'),
            GDT_File('product_image').images().no_delete(True).label('shop_product_image'),
            GDT_MoneyAmount('product_price').not_null().min(0),
            GDT_MoneyAmount('product_cost').min(0),
            GDT_String('product_tax_category').maxlen(64),
            GDT_Bool('product_published').not_null().initial('0'),
            GDT_Bool('product_catalogue').not_null().initial('1'),
            GDT_Bool('product_packaging').not_null().initial('0'),
            GDT_Bool('product_needs_shipping').not_null().initial('0'),
            GDT_Decimal('product_width').digits(9, 3).min(0.001),
            GDT_Decimal('product_depth').digits(9, 3).min(0.001),
            GDT_Decimal('product_height').digits(9, 3).min(0.001),
            GDT_String('product_dimension_unit').maxlen(16),
            GDT_Decimal('product_weight').digits(9, 3).min(0),
            GDT_String('product_weight_unit').maxlen(16),
        ]

    def name_column(self):
        return self.table().column('product_name')

    def render_name(self):
        return self.gdo_val('product_name')
