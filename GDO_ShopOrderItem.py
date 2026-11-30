from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_Serialize import GDT_Serialize
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_UInt import GDT_UInt
from gdo.core.GDT_Decimal import GDT_Decimal
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.payment.GDO_Order import GDO_Order
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDT_AfterPayment import GDT_AfterPayment


class GDO_ShopOrderItem(GDO):
    """Order-line values are snapshots; the product reference is an identity."""

    def gdo_columns(self):
        return [GDT_AutoInc('order_item_id'),
                GDT_Object('order_item_order').table(GDO_Order.table()).not_null(),
                GDT_Object('order_item_product').table(GDO_ShopProduct.table()).not_null(),
                GDT_String('order_item_name').maxlen(255).not_null(),
                GDT_UInt('order_item_quantity').min(1).not_null(),
                GDT_UInt('order_item_cancelled').not_null().initial('0'),
                GDT_MoneyAmount('order_item_unit_price').not_null(),
                GDT_MoneyAmount('order_item_discount').not_null(),
                GDT_MoneyAmount('order_item_tax').not_null(),
                GDT_Bool('order_item_shipping').not_null(),
                GDT_AfterPayment('order_item_after_paid'),
                GDT_Decimal('order_item_weight').digits(9, 3).min(0),
                GDT_String('order_item_weight_unit').maxlen(16),
                GDT_Serialize('order_item_tax_rule').not_null()]
