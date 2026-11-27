import re

from gdo.base.Application import Application
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug


class SlugService:
    @staticmethod
    def validate(slug):
        if not isinstance(slug, str) or len(slug) > 120 or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug, flags=re.ASCII):
            raise ValueError('Use lowercase letters, numbers and single hyphens')
        return slug

    @staticmethod
    def create(values):
        slug = SlugService.validate(values.get('product_slug'))
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            item = GDO_ShopProduct.blank(values).insert()
            GDO_ShopSlug.blank({'slug_name': slug, 'slug_product': str(item.get_id())}).insert()
            if owns:
                db.commit()
            return item
        except BaseException:
            if owns:
                db.rollback()
            raise
