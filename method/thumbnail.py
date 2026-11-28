from io import BytesIO
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from gdo.base.Application import Application
from gdo.base.Method import Method
from gdo.core.GDO_File import GDO_File
from gdo.core.GDT_UInt import GDT_UInt
from gdo.file.GDT_FileOut import GDT_FileOut
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct


def thumbnail_png(path):
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(path) as source:
            source = ImageOps.exif_transpose(source)
            source.thumbnail((256, 256), Image.Resampling.LANCZOS)
            canvas = Image.new('RGBA', (256, 256), (255, 255, 255, 0))
            source = source.convert('RGBA')
            canvas.alpha_composite(source, ((256 - source.width) // 2, (256 - source.height) // 2))
            out = BytesIO()
            canvas.save(out, format='PNG', optimize=True)
            return out.getvalue()


class thumbnail(Method):
    def gdo_connectors(self):
        return 'web'

    def gdo_parameters(self):
        return [GDT_UInt('product').min(1).not_null().positional()]

    def gdo_execute(self):
        table = GDO_ShopProduct.table()
        product = (table.select().where(f"product_id={int(self.param_value('product'))} AND "
                                        'product_published=1 AND product_catalogue=1')
                   .first().nocache().exec().fetch_object())
        image_id = product.gdo_val('product_image') if product else None
        file = GDO_File.table().get_by_aid(image_id) if image_id else None
        if not file or not file.is_image():
            return self.err('shop_product_not_found')
        try:
            data = thumbnail_png(file.get_path())
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            return self.err('shop_product_not_found')
        Application.header('Content-Type', 'image/png')
        Application.header('Content-Length', str(len(data)))
        result = GDT_FileOut()
        result._handle = BytesIO(data)
        return result
