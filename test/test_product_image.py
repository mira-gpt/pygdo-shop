from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.ProductImage import product_image
from gdo.shop.module_shop import module_shop


class ProductImageTest(GDOTestCase):
    def setUp(self):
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
        with patch('gdo.shop.ProductImage.GDO_File.table') as table:
            table.return_value.get_by_aid.return_value = file
            image = product_image(product)
        self.assertEqual('/preview', image._href)
        self.assertEqual(('&lt;example&gt;',), image._alt_args)
