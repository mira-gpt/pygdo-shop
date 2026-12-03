from itertools import islice

from gdo.base.Application import Application
from gdo.base.GDT_RawResponse import GDT_RawResponse
from gdo.base.Util import html
from gdo.pdf.GDT_PDF import GDT_PDF
from gdo.shop.method.cart import cart


_PDF_MAX_ROWS = 200
_PDF_STYLE = """
@page { size: A4; margin: 18mm; }
body { font: 11pt sans-serif; color: #17243a; }
h1 { margin: 0 0 14pt; font-size: 22pt; }
table { width: 100%; border-collapse: collapse; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th, td { padding: 7pt; border-bottom: 1px solid #cbd5e1; text-align: right; }
th:first-child { text-align: left; overflow-wrap: anywhere; width: 44%; }
thead { background: #eaf0f7; }
td { white-space: nowrap; }
.shop-cart-summary { margin-top: 12pt; text-align: right; break-inside: avoid; }
.shop-cart-summary p { margin-top: 5pt; color: #405068; }
"""


class cart_pdf(cart):
    def gdo_connectors(self):
        return 'web'

    def _problem(self, key, status):
        return GDT_RawResponse(self.t(key, ()).encode('utf-8'), 'text/plain; charset=UTF-8', status)

    async def gdo_execute(self):
        if not Application.IS_HTTP:
            return self.err('shop_cart_pdf_http_only')
        Application.header('Cache-Control', 'private, no-store')
        entries = list(islice(self.cart_entries(), _PDF_MAX_ROWS + 1))
        if len(entries) > _PDF_MAX_ROWS:
            return self._problem('shop_cart_pdf_too_large', '422 Unprocessable Content')
        lang = html(Application.get_lang_iso())
        title = html(self.t('mt_shop_cart', ()))
        body = self.cart_html(entries, printable=True)
        document = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
                    f'<title>{title}</title><style>{_PDF_STYLE}</style></head><body>{body}</body></html>')
        try:
            return await GDT_PDF.from_html(document, filename='cart.pdf')
        except (ImportError, OSError):
            return self._problem('shop_cart_pdf_unavailable', '503 Service Unavailable')
