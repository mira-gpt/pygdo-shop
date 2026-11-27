from datetime import datetime, timezone

from gdo.base.Method import Method
from gdo.core.GDT_Object import GDT_Object
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse


class stock(Method):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_Object('warehouse').table(GDO_ShopWarehouse.table()).not_null().positional()]

    def gdo_execute(self):
        warehouse_id = int(self.param_value('warehouse').get_id())
        balances = (GDO_ShopStock.table().select().where(f'stock_warehouse={warehouse_id}')
                    .order('stock_product ASC').nocache().exec())
        holds = GDO_ShopReservation.table()
        cutoff = holds.quote(datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'))
        lines = []
        while (balance := balances.fetch_object()) is not None:
            product_id = int(balance.gdo_val('stock_product'))
            product = GDO_ShopProduct.table().get_by_id(str(product_id))
            if not product:
                continue
            active = (holds.select().where(f'reservation_warehouse={warehouse_id} AND reservation_product={product_id} '
                      f"AND reservation_state='held' AND reservation_expires>{cutoff}").nocache().exec())
            reserved = 0
            while (hold := active.fetch_object()) is not None:
                reserved += int(hold.gdo_val('reservation_quantity'))
            on_hand = int(balance.gdo_val('stock_on_hand'))
            lines.append(self.t('shop_stock_row', (product.render_name(), on_hand, reserved, on_hand - reserved)))
        if not lines:
            return self.reply('shop_stock_empty')
        return self.reply('%s', ('\n'.join(lines),))
