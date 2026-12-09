from pathlib import Path
import unittest
from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.base.Trans import Trans
from gdo.form.GDT_CSRF import GDT_CSRF
from gdo.pdf.GDT_PDF import GDT_PDF
from gdo.shop.method.cart import cart
from gdo.shop.method.cart_pdf import cart_pdf


class CartViewTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        Application.mode(Mode.render_html)

    async def test_web_and_pdf_use_same_lines_and_only_web_has_actions(self):
        entries = [('Duck <Mug>', 'duck-mug', 2, '299.9900'),
                   ('Nicht verfügbar', 'old-item', None, None)]
        lang_dir = Path(__file__).resolve().parents[1] / 'lang'
        english = {}
        with (patch.object(Trans, 'EN', english),
              patch.object(Trans, 'CACHE', {'en': english}),
              patch.object(Application, 'IS_HTTP', True),
              patch.object(Application, 'header'),
              patch('gdo.shop.method.cart.CheckoutService.public_shop_closed', return_value=False),
              patch.object(GDT_CSRF, 'render_form', return_value='<input type="hidden" name="csrf" value="nonce">') as csrf,
              patch.object(cart, 'cart_entries', return_value=iter(entries)),
              Trans('de')):
            Trans._load_file(str(lang_dir / 'shop_de.toml'))
            page = cart()
            page._env_user = None
            web = page.gdo_execute().render_html()
            with (patch.object(cart_pdf, 'cart_entries', return_value=iter(entries)),
                  patch.object(GDT_PDF, 'from_html', return_value='pdf') as render):
                self.assertEqual('pdf', await cart_pdf().gdo_execute())
            print_html = render.call_args.args[0]
            self.assertEqual('cart.pdf', render.call_args.kwargs['filename'])
        for markup in (web, print_html):
            self.assertIn('<table>', markup)
            self.assertIn('Einzelpreis', markup)
            self.assertIn('Duck &lt;Mug&gt;', markup)
            self.assertIn('Nicht verfügbar', markup)
            self.assertIn('599,98 EUR', markup)
            self.assertIn('Keine Rechnung', markup)
        self.assertIn('/shop.remove.duck-mug.html', web)
        self.assertIn('method="post" action="/shop.remove.duck-mug.html', web)
        self.assertEqual(2, web.count('name="csrf" value="nonce"'))
        csrf.assert_called_once_with()
        self.assertIn('/shop.checkout.html', web)
        self.assertIn('/shop.cart_pdf.html', web)
        self.assertNotIn('<a ', print_html)
        self.assertNotIn('<form ', print_html)

    async def test_pdf_endpoint_does_not_render_without_http(self):
        method = cart_pdf()
        with (patch.object(Application, 'IS_HTTP', False),
              patch.object(method, 'cart_entries') as entries,
              patch.object(method, 'err')):
            await method.gdo_execute()
        entries.assert_not_called()
        self.assertEqual('web', method.gdo_connectors())
        self.assertTrue(method.gdo_needs_authentication())
