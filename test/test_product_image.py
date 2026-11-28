from unittest.mock import MagicMock, patch
from io import BytesIO
from PIL import Image

from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.ProductImage import product_image
from gdo.shop.module_shop import module_shop
from gdo.shop.method.thumbnail import thumbnail, thumbnail_png


class ProductImageTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)

    def test_image_field_accepts_only_images(self):
        field = GDO_ShopProduct.blank().column('product_image')
        self.assertEqual({'image/png', 'image/jpeg'}, set(field._mimes))
        self.assertFalse(field.is_not_null())

    def test_no_image_has_no_markup(self):
        product = MagicMock()
        product.gdo_val.return_value = None
        self.assertIsNone(product_image(product))

    def test_existing_cover_is_not_overwritten(self):
        product = MagicMock()
        product.gdo_val.return_value = '123'
        with patch('gdo.core.GDO_File.GDO_File.from_path') as load:
            module_shop()._seed_product_image(product, 'miraconnect')
        load.assert_not_called()
        product.save_val.assert_not_called()

    def test_missing_cover_is_seeded_from_bundled_art(self):
        product = MagicMock()
        product.gdo_val.return_value = None
        with patch('gdo.core.GDO_File.GDO_File.from_path') as load:
            load.return_value.save.return_value.get_id.return_value = '42'
            module_shop()._seed_product_image(product, 'miraconnect')
        self.assertTrue(load.call_args.args[0].endswith('/img/miraconnect.png'))
        product.save_val.assert_called_once_with('product_image', '42')

    def test_cover_uses_preview_and_escaped_alt(self):
        product = MagicMock()
        product.gdo_val.side_effect = lambda key: {'product_image': '42', 'product_name': '<example>'}[key]
        file = MagicMock()
        file.is_image.return_value = True
        file.get_preview_href.return_value = '/preview'
        product.get_id.return_value = '7'
        with patch('gdo.shop.ProductImage.GDO_File.table') as table, \
             patch('gdo.shop.ProductImage.href', return_value='/thumbnail'):
            table.return_value.get_by_aid.return_value = file
            image = product_image(product)
        self.assertEqual('/thumbnail', image._href)
        self.assertEqual(('&lt;example&gt;',), image._alt_args)

    def test_thumbnail_is_square_and_preserves_aspect_ratio(self):
        source = BytesIO()
        Image.new('RGB', (400, 200), 'red').save(source, format='PNG')
        source.seek(0)
        with Image.open(BytesIO(thumbnail_png(source))) as thumbnail:
            self.assertEqual((256, 256), thumbnail.size)
            self.assertEqual(0, thumbnail.getpixel((0, 0))[3])
            self.assertEqual((255, 0, 0, 255), thumbnail.getpixel((128, 128)))

    def test_zoom_uses_original_image(self):
        product = MagicMock()
        product.get_id.return_value = '7'
        product.gdo_val.side_effect = lambda key: {'product_image': '42', 'product_name': 'Example'}[key]
        file = MagicMock()
        file.is_image.return_value = True
        file.get_preview_href.return_value = '/original'
        with patch('gdo.shop.ProductImage.GDO_File.table') as table, \
             patch('gdo.shop.ProductImage.href', return_value='/thumbnail'), \
             patch('gdo.shop.ProductImage.t', return_value='Close'):
            table.return_value.get_by_aid.return_value = file
            image = product_image(product, zoom=True)
        self.assertEqual('/thumbnail', image._href)
        self.assertEqual('/original', image.get_attrs()['data-shop-full-image'])

    def test_thumbnail_only_queries_published_catalogue_products(self):
        method = thumbnail()
        method.param_value = lambda key: 7
        method.err = MagicMock(return_value='not found')
        with patch('gdo.shop.method.thumbnail.GDO_ShopProduct.table') as table:
            table.return_value.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
            self.assertEqual('not found', method.gdo_execute())
            where = table.return_value.select.return_value.where.call_args.args[0]
            self.assertIn('product_published=1', where)
            self.assertIn('product_catalogue=1', where)
