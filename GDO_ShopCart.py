from gdo.base.GDO import GDO
from gdo.core.GDT_User import GDT_User
from gdo.payment.WithOrdering import WithOrdering


class GDO_ShopCart(GDO, WithOrdering):
    def gdo_columns(self):
        return [GDT_User('cart_owner').primary()]

    def gdo_can_purchase(self, user):
        # Payment must remain inaccessible until checkout can atomically reserve
        # stock and coupons and handle late confirmations.
        return False

    def gdo_order_items(self, user, lock=False):
        from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
        from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
        from gdo.base.Application import Application

        owner = int(self.gdo_val('cart_owner'))
        if owner <= 0 or owner != int(user.get_id()):
            raise ValueError('Cart belongs to another user')
        if lock and not Application.db().is_in_transaction():
            raise ValueError('Locking cart items requires a transaction')
        query = GDO_ShopCartItem.table().select().where(f'item_owner={owner}').order('item_product ASC').nocache()
        if lock:
            query = query.for_update()
        result = query.exec()
        lines = []
        while (row := result.fetch_object()) is not None:
            quantity = int(row.gdo_val('item_quantity'))
            if quantity == 0:
                continue
            if quantity < 0:
                raise ValueError('Invalid cart quantity')
            product_id = int(row.gdo_val('item_product'))
            query = GDO_ShopProduct.table().select().where(f'product_id={product_id}').first().nocache()
            if lock:
                query = query.for_update()
            product = query.exec().fetch_object()
            if (product is None or product.gdo_val('product_published') != '1' or
                    product.gdo_val('product_catalogue') != '1'):
                raise ValueError('Cart contains an unavailable product')
            lines.append({'product_id': product_id, 'name': product.gdo_val('product_name'),
                          'quantity': quantity, 'unit_price': product.gdo_val('product_price'),
                          'tax_category': product.gdo_val('product_tax_category'),
                          'weight': product.gdo_val('product_weight'),
                          'weight_unit': product.gdo_val('product_weight_unit'),
                          'after_paid': product.gdo_val('prod_after_paid'),
                          'product_type': 'physical' if product.gdo_val('product_needs_shipping') == '1' else 'digital'})
        return lines
