from gdo.base.GDO import GDO
from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_UInt import GDT_UInt
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


class GDO_ShopPackageCapacity(GDO):
    """A verified homogeneous capacity, not a general 3D packing rule."""

    def gdo_columns(self):
        return [GDT_Object('pc_package').table(GDO_ShopProduct.table()).primary(),
                GDT_Object('pc_product').table(GDO_ShopProduct.table()).primary(),
                GDT_UInt('pc_quantity').min(1).not_null()]
