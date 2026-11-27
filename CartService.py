from decimal import Decimal

from gdo.base.Application import Application
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopCart import GDO_ShopCart


class CartService:
    """Owner-scoped cart operations. No stock is reserved until checkout."""

    @staticmethod
    def change(owner_id, slug, quantity=None):
        owner_id = int(owner_id)
        if owner_id <= 0 or (quantity is not None and
                             (type(quantity) is not int or quantity == 0 or abs(quantity) > 1000000)):
            raise ValueError('Invalid owner or quantity')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            carts = GDO_ShopCart.table()
            cart = (carts.select().where(f'cart_owner={owner_id}').for_update()
                    .first().nocache().exec().fetch_object())
            if cart is None:
                GDO_ShopCart.blank({'cart_owner': str(owner_id)}).insert()
            products = GDO_ShopProduct.table()
            item = (products.select().where(f'product_slug={products.quote(slug)}')
                    .for_update().first().nocache().exec().fetch_object())
            if item is None or (quantity is not None and quantity > 0 and
                                (item.gdo_val('product_published') != '1' or
                                 item.gdo_val('product_catalogue') != '1')):
                raise ValueError('Product not found')
            product_id = int(item.get_id())
            cart_items = GDO_ShopCartItem.table()
            where = f'item_owner={owner_id} AND item_product={product_id}'
            existing = cart_items.select().where(where).for_update().first().nocache().exec().fetch_object()
            if quantity is None:
                if existing:
                    existing.delete()
            elif existing:
                total = int(existing.gdo_val('item_quantity')) + quantity
                if total < 0 or total > 1000000:
                    raise ValueError('Quantity outside allowed range')
                existing.save_val('item_quantity', str(total))
            else:
                if quantity < 0:
                    raise ValueError('Cannot subtract an absent item')
                GDO_ShopCartItem.blank({'item_owner': str(owner_id), 'item_product': str(product_id),
                                        'item_quantity': str(quantity)}).insert()
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise

    @staticmethod
    def total(lines):
        """Unrounded EUR subtotal; tax, discounts and shipping are not included."""
        total = Decimal('0')
        for price, quantity in lines:
            value = Decimal(str(price))
            if not value.is_finite() or value < 0 or not isinstance(quantity, int) or quantity < 0:
                raise ValueError('Invalid cart line')
            total += value * quantity
        return total
