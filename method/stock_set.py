from datetime import datetime, timezone
from gdo.shop.ShopParamForm import ShopParamForm
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_ObjectSelect import GDT_ObjectSelect
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.StockService import StockService


class stock_set(ShopParamForm):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_parameters(self):
        return [GDT_Object('warehouse').table(GDO_ShopWarehouse.table()).not_null().positional(),
                GDT_ObjectSelect('product').table(GDO_ShopProduct.table()).autocomplete().not_null().positional(),
                GDT_UInt('quantity').not_null().positional()]

    def form_submitted(self):
        try:
            StockService.set_on_hand(self.param_value('warehouse').get_id(), self.param_value('product').get_id(),
                                     int(self.param_val('quantity')), datetime.now(timezone.utc))
        except ValueError:
            return self.err('shop_stock_invalid')
        return self.reply('shop_stock_updated')
