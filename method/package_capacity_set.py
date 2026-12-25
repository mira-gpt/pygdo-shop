from gdo.shop.ShopParamForm import ShopParamForm
from gdo.core.GDT_ObjectSelect import GDT_ObjectSelect
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.PackingService import PackingService


class package_capacity_set(ShopParamForm):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_parameters(self):
        return [GDT_ObjectSelect('package').table(GDO_ShopProduct.table()).autocomplete().not_null().positional(),
                GDT_ObjectSelect('product').table(GDO_ShopProduct.table()).autocomplete().not_null().positional(),
                GDT_UInt('quantity').min(1).not_null().positional()]

    def form_submitted(self):
        try:
            PackingService.set_capacity(self.param_value('package').get_id(), self.param_value('product').get_id(),
                                        int(self.param_val('quantity')))
        except ValueError:
            return self.err('shop_capacity_invalid')
        return self.reply('shop_capacity_updated')
