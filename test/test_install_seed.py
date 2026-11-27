from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.shop.module_shop import module_shop


class ShopSeedTest(GDOTestCase):
    async def test_mogwai_seeds_catalogue_product(self):
        products, slugs = MagicMock(), MagicMock()
        products.get_by_vals.return_value = None
        slugs.get_by_vals.return_value = None
        with patch('gdo.base.Application.Application.config', return_value='mogwai.mira-gpt.org'), \
             patch('gdo.shop.module_shop.GDO_ShopProduct.table', return_value=products), \
             patch('gdo.shop.module_shop.GDO_ShopSlug.table', return_value=slugs), \
             patch('gdo.shop.SlugService.SlugService.create') as create:
            await module_shop().gdo_install()
        create.assert_called_once_with({
            'product_slug': 'pygdo-8-0-3-core', 'product_name': 'PyGDOv8.0.3 Core',
            'product_description': 'The PyGDOv8.0.3 Core System is the base of all pygdo modules. 1 Lifelong usage + updates for one host. CORE ONLY!',
            'product_price': '299.99', 'product_published': '1', 'product_catalogue': '1',
            'product_packaging': '0', 'product_needs_shipping': '0',
        })

    async def test_other_host_does_not_seed(self):
        with patch('gdo.base.Application.Application.config', return_value='other.example'), \
             patch('gdo.shop.SlugService.SlugService.create') as create:
            await module_shop().gdo_install()
        create.assert_not_called()

    async def test_existing_product_or_reserved_slug_is_not_overwritten(self):
        for product_exists, slug_exists in ((True, False), (False, True)):
            with self.subTest(product_exists=product_exists, slug_exists=slug_exists):
                products, slugs = MagicMock(), MagicMock()
                products.get_by_vals.return_value = object() if product_exists else None
                slugs.get_by_vals.return_value = object() if slug_exists else None
                with patch('gdo.base.Application.Application.config', return_value='mogwai.mira-gpt.org'), \
                     patch('gdo.shop.module_shop.GDO_ShopProduct.table', return_value=products), \
                     patch('gdo.shop.module_shop.GDO_ShopSlug.table', return_value=slugs), \
                     patch('gdo.shop.SlugService.SlugService.create') as create:
                    await module_shop().gdo_install()
                create.assert_not_called()
