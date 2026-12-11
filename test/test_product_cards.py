from unittest.mock import MagicMock, patch

from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct, display_price
from gdo.shop.method.products import products
from gdo.shop.method.product import product


class ProductCardsTest(GDOTestCase):
    def setUp(self):
        Application.mode(Mode.render_cli)

    def test_price_keeps_precision_without_unnecessary_zeros(self):
        self.assertEqual('14.49', display_price('14.4900'))
        self.assertEqual('600.00', display_price('600.0000'))
        self.assertEqual('1.2345', display_price('1.2345'))

    def test_previous_price_is_optional_and_display_only_on_both_cards(self):
        item = MagicMock()
        fields = {'product_slug': 'duck', 'product_name': 'Duck', 'product_price': '10.00'}
        item.gdo_val.side_effect = fields.get
        with (patch('gdo.shop.ProductImage.product_image', return_value=None),
              patch('gdo.shop.GDO_ShopProduct.href', return_value='/product'),
              patch('gdo.shop.GDO_ShopProduct.t', return_value='Previous price')):
            for old, shown in ((None, False), ('9', False), ('10.0000', False), ('13.37', True)):
                fields['product_old_price'] = old
                for detailed in (False, True):
                    with self.subTest(old=old, detailed=detailed):
                        card = GDO_ShopProduct.render_card(item, detailed=detailed)
                        self.assertIn('10.00 EUR', card)
                        self.assertEqual(shown, 'Previous price: <del>13.37 EUR</del>' in card)

    def test_product_page_title_escapes_product_name(self):
        method = product()
        method._product_title = 'Duck & <Friends>'
        self.assertEqual('Duck &amp; &lt;Friends&gt;', method.gdo_render_title())

    def test_new_flag_shows_decorative_star_and_localized_label_on_both_cards(self):
        item = MagicMock()
        fields = {'product_slug': 'duck', 'product_name': 'Duck', 'product_price': '10.00'}
        item.gdo_val.side_effect = fields.get
        with (patch('gdo.shop.ProductImage.product_image', return_value=None),
              patch('gdo.shop.GDO_ShopProduct.href', return_value='/product'),
              patch('gdo.shop.GDO_ShopProduct.t', return_value='Neu') as translate):
            for value in ('0', '1'):
                fields['product_show_as_new'] = value
                for detailed in (False, True):
                    with self.subTest(value=value, detailed=detailed):
                        card = GDO_ShopProduct.render_card(item, detailed=detailed)
                        self.assertEqual(value == '1', 'class="shop-new-badge"' in card)
                        self.assertEqual(value == '1', 'aria-hidden="true"' in card)
                        self.assertEqual(value == '1', 'Neu</span>' in card)
            translate.assert_called_with('shop_product_new')

    def test_description_excerpt_collapses_whitespace_and_keeps_a_hard_limit(self):
        self.assertEqual('Short description', product.description_excerpt('  Short\n description  '))
        self.assertEqual('a' * 191 + '…', product.description_excerpt('a' * 220))
        excerpt = product.description_excerpt('word ' * 60)
        self.assertLessEqual(len(excerpt), 192)
        self.assertTrue(excerpt.endswith('word…'))

    def test_digital_product_available_without_stock(self):
        method = product()
        method.param_val = MagicMock(return_value='digital')
        method.t = MagicMock(side_effect=lambda key, args: key)
        item = MagicMock()
        item.gdo_val.side_effect = {'product_name': 'Digital', 'product_needs_shipping': '0',
                                    'product_price': '3.4900', 'product_long_description': 'Original',
                                    'product_slug': 'digital'}.get
        item.translations.return_value = {'product_name': 'Digital & Friends',
                                          'product_long_description': 'Lang\n "text" & mehr'}
        item.render_card.return_value = 'card'
        with patch.object(Application, 'IS_HTTP', True), \
             patch('gdo.shop.method.product.GDO_ShopProduct.table') as table, \
             patch('gdo.shop.method.product.StockService.has_available') as stock, \
             patch('gdo.shop.method.product.sitename', return_value='GDO <Test>'), \
             patch('gdo.shop.method.product.href', return_value='/shop'):
            table.return_value.select.return_value.where.return_value.first.return_value.nocache.return_value.exec.return_value.fetch_object.return_value = item
            method.gdo_execute()
        stock.assert_not_called()
        self.assertEqual('shop_digital_available', item.render_card.call_args.kwargs['availability'])
        self.assertEqual('/shop', item.render_card.call_args.kwargs['add_url'])
        self.assertEqual('Digital &amp; Friends', method.gdo_render_title())
        self.assertEqual('3.49 EUR - GDO &lt;Test&gt; Shop - Lang &quot;text&quot; &amp; mehr',
                         method.gdo_render_descr())

    def test_catalogue_uses_separate_escaped_cards(self):
        method = products()
        method.param_val = MagicMock(return_value='')
        method.t = MagicMock(side_effect=lambda key, args: key)
        first = MagicMock()
        first.gdo_val.side_effect = {'product_slug': 'first', 'product_name': '<First>', 'product_price': '14.4900'}.get
        second = MagicMock()
        second.gdo_val.side_effect = {'product_slug': 'second', 'product_name': 'Second', 'product_price': '600.0000'}.get
        first.render_card.side_effect = lambda **kwargs: GDO_ShopProduct.render_card(first, **kwargs)
        second.render_card.side_effect = lambda **kwargs: GDO_ShopProduct.render_card(second, **kwargs)
        with patch.object(Application, 'IS_HTTP', True), \
             patch('gdo.shop.method.products.GDO_ShopProduct.table') as table, \
             patch.object(GDO_ShopProduct, 'translations_for',
                          return_value={first.translation_object_key(): {'product_name': '<First DE>'}}) as load, \
             patch('gdo.shop.method.products.href', return_value='/shop'), \
             patch('gdo.shop.GDO_ShopProduct.href', return_value='/product'), \
             patch('gdo.shop.ProductImage.product_image', return_value=None):
            table.return_value.select.return_value.where.return_value.order.return_value.nocache.return_value.exec.return_value.fetch_object.side_effect = [first, second, None]
            content = method.gdo_execute().render_html()
        self.assertEqual(2, content.count('<article class="shop-card">'))
        load.assert_called_once_with([first, second])
        self.assertIn('&lt;First DE&gt;', content)
        self.assertIn('14.49 EUR', content)
        self.assertIn('600.00 EUR', content)
        self.assertNotIn('14.4900 EUR', content)

    def test_detail_card_escapes_text_and_shows_availability(self):
        item = MagicMock()
        item.gdo_val.side_effect = {'product_name': '<Name>', 'product_price': '14.4900',
                                    'product_description': '<script>'}.get
        long_text = '<License>\n\nGitHub: https://github.com/gizmore/pygdo\nGitHub: javascript:alert(1)'
        with patch('gdo.shop.ProductImage.product_image', return_value=None):
            content = GDO_ShopProduct.render_card(item, detailed=True, availability='Unavailable',
                                                  translations={'product_long_description': long_text})
        self.assertIn('&lt;Name&gt;', content)
        self.assertIn('&lt;script&gt;', content)
        self.assertIn('&lt;License&gt;', content)
        self.assertIn('<a href="https://github.com/gizmore/pygdo">gizmore/pygdo</a>', content)
        self.assertNotIn('href="javascript:', content)
        self.assertIn('14.49 EUR', content)
        self.assertIn('Unavailable', content)
        self.assertNotIn('shop-detail-buy', content)
