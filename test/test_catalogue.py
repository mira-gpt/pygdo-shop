from unittest.mock import MagicMock, patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.method.product import product
from gdo.shop.method.products import products
from gdo.shop.method.search import search
from gdotest.TestUtil import GDOTestCase


class CatalogueTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)

    def test_catalogue_filters_unpublished_and_packaging_only(self):
        method = products()
        method.t = MagicMock(return_value='empty')
        method.reply = MagicMock()
        table = MagicMock()
        result = table.select.return_value
        result.where.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        with patch('gdo.shop.method.products.GDO_ShopProduct.table', return_value=table):
            method.gdo_execute()
        result.where.assert_called_once_with('product_published=1 AND product_catalogue=1')
        method.reply.assert_called_once_with('%s', ('empty',))

    def test_search_is_quoted_and_keeps_visibility_filter(self):
        method = products()
        method.param_val = MagicMock(return_value="mug' OR 1=1")
        method.t = MagicMock(return_value='empty')
        method.reply = MagicMock()
        table = MagicMock()
        query = table.select.return_value.where.return_value
        query.order.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        table.quote.return_value = "'escaped'"
        with patch('gdo.shop.method.products.GDO_ShopProduct.table', return_value=table), \
                patch('gdo.shop.method.products.Application.IS_HTTP', False):
            method.gdo_execute()
        table.select.return_value.where.assert_called_once_with('product_published=1 AND product_catalogue=1')
        table.quote.assert_called_once_with("mug' OR 1=1")
        query.where.assert_called_once_with("(LOCATE('escaped', product_name)>0 OR LOCATE('escaped', product_slug)>0)")

    def test_sandbox_notice_is_only_visible_in_sandbox_checkout(self):
        prefix = 'gdo.shop.method.products'
        table = MagicMock()
        table.select.return_value.where.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        method = products()
        method.t = MagicMock(side_effect=lambda key, _: key)
        with patch(f'{prefix}.GDO_ShopProduct.table', return_value=table), \
                patch.object(GDO_ShopProduct, 'translations_for', return_value={}), \
                patch(f'{prefix}.href', return_value='/shop'), \
                patch.object(Application, 'IS_HTTP', True), \
                patch(f'{prefix}.CheckoutService.checkout_environment', side_effect=['sandbox', 'live']):
            self.assertIn('role="status">shop_sandbox_catalogue_notice', method.gdo_execute().render_html())
            self.assertNotIn('shop_sandbox_catalogue_notice', method.gdo_execute().render_html())

    def test_closed_catalogue_shows_products_but_not_cart(self):
        prefix = 'gdo.shop.method.products'
        table, item = MagicMock(), MagicMock()
        item.render_card.return_value = '<article>Preview product</article>'
        table.select.return_value.where.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.side_effect = [item, None]
        method = products()
        method.t = MagicMock(side_effect=lambda key, _: key)
        with patch(f'{prefix}.GDO_ShopProduct.table', return_value=table), \
                patch.object(GDO_ShopProduct, 'translations_for', return_value={}), \
                patch(f'{prefix}.href', side_effect=lambda module, method: f'/{module}.{method}'), \
                patch.object(Application, 'IS_HTTP', True), \
                patch(f'{prefix}.CheckoutService.public_shop_closed', return_value=True):
            output = method.gdo_execute().render_html()
        self.assertIn('shop-catalog shop-preview', output)
        self.assertIn('shop_coming_soon', output)
        self.assertIn('Preview product', output)
        self.assertNotIn('/shop.cart', output)

    def test_search_form_redirects_to_encoded_catalogue_route(self):
        method = search()
        self.assertFalse(method.gdo_needs_authentication())
        method.param_val = MagicMock(return_value='  blue mug  ')
        with patch('gdo.shop.method.search.href', return_value='/search-result') as make_href, \
                patch('gdo.shop.method.search.GDT_Redirect') as redirect:
            method.form_submitted()
        make_href.assert_called_once_with('shop', 'products', positional=('blue mug',))
        redirect.return_value.href.assert_called_once_with('/search-result')

    def test_web_catalogue_links_to_products_and_escapes_labels(self):
        method = products()
        method.t = MagicMock(return_value='<script>bad</script>')
        table = MagicMock()
        item = MagicMock()
        item.gdo_val.side_effect = {'product_slug': 'mug', 'product_name': '<script>bad</script>',
                                    'product_price': '12.00'}.get
        item.render_card.side_effect = lambda **kwargs: GDO_ShopProduct.render_card(item, **kwargs)
        table.select.return_value.where.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.side_effect = [item, None]
        with patch('gdo.shop.method.products.GDO_ShopProduct.table', return_value=table), \
                patch.object(GDO_ShopProduct, 'translations_for', return_value={}), \
                patch('gdo.shop.method.products.Application.IS_HTTP', True), \
                patch('gdo.shop.method.products.href', return_value='/shop') as make_href, \
                patch('gdo.shop.GDO_ShopProduct.href', return_value='/mug') as product_href, \
                patch('gdo.shop.ProductImage.product_image', return_value=None):
            html = method.gdo_execute().render_html()
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        product_href.assert_called_once_with('shop', 'product', positional=('mug',))
        make_href.assert_any_call('shop', 'cart')

    def test_detail_quotes_slug_and_filters_visibility(self):
        method = product()
        method.param_val = MagicMock(return_value="x' OR 1=1")
        method.err = MagicMock()
        table = MagicMock()
        table.quote.return_value = "'escaped'"
        query = table.select.return_value
        query.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        aliases = MagicMock()
        aliases.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = None
        with patch('gdo.shop.method.product.GDO_ShopProduct.table', return_value=table), \
                patch('gdo.shop.method.product.GDO_ShopSlug.table', return_value=aliases):
            method.gdo_execute()
        table.quote.assert_called_once_with("x' OR 1=1")
        query.where.assert_called_once_with("product_slug='escaped' AND product_published=1 AND product_catalogue=1")
        method.err.assert_called_once_with('shop_product_not_found')

    def test_old_slug_redirects_directly_to_current_slug(self):
        method = product()
        method.param_val = MagicMock(return_value='old')
        table = MagicMock()
        table.quote.return_value = "'old'"
        query = table.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value
        current = MagicMock()
        current.gdo_val.return_value = 'newest'
        query.fetch_object.side_effect = [None, current]
        aliases = MagicMock()
        alias = aliases.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value
        alias.gdo_val.return_value = '7'
        with patch('gdo.shop.method.product.GDO_ShopProduct.table', return_value=table), \
                patch('gdo.shop.method.product.GDO_ShopSlug.table', return_value=aliases), \
                patch('gdo.shop.method.product.Application.IS_HTTP', True), \
                patch('gdo.shop.method.product.href', return_value='/shop.product.newest.html') as make_href, \
                patch('gdo.shop.method.product.GDT_Redirect') as redirect:
            method.gdo_execute()
        make_href.assert_called_once_with('shop', 'product', positional=('newest',))
        redirect.return_value.href.assert_called_once_with('/shop.product.newest.html')
