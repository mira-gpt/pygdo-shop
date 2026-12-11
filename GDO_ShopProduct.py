import re

from gdo.base.GDO import GDO
from gdo.core.GDT_AutoInc import GDT_AutoInc
from gdo.core.GDT_Bool import GDT_Bool
from gdo.core.GDT_String import GDT_String
from gdo.core.GDT_Decimal import GDT_Decimal
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount
from gdo.file.GDT_File import GDT_File
from gdo.language.GDT_I18n import GDT_I18n, GDT_I18nText
from gdo.language.WithTranslation import WithTranslation
from gdo.shop.GDT_AfterPayment import GDT_AfterPayment
from decimal import Decimal
from gdo.base.Trans import t
from gdo.base.Util import html
from gdo.base.util.href import href


_GITHUB_REPO_LINE = re.compile(r'^GitHub: (https://github\.com/([a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+))$', re.MULTILINE)
_NEW_BADGE_STAR = ('<svg class="shop-new-star" viewBox="0 0 24 24" aria-hidden="true" data-gdo-glint>'
                   '<path fill="currentColor" d="M12 1l2.8 7.2 7.7.5-6 4.8 2 7.5-6.5-4.3L5.5 21l2-7.5-6-4.8 7.7-.5z"/>'
                   '</svg>')


def _render_long_description(text):
    return _GITHUB_REPO_LINE.sub(lambda match: f'GitHub: <a href="{match[1]}">{match[2]}</a>', html(text))


def display_price(value):
    amount = format(Decimal(str(value)), 'f')
    whole, _, fraction = amount.partition('.')
    return f'{whole}.{fraction.rstrip("0").ljust(2, "0")}'


class GDO_ShopProduct(WithTranslation, GDO):
    def gdo_columns(self):
        return [
            GDT_AutoInc('product_id'),
            GDT_String('product_slug').maxlen(120).not_null().unique(),
            GDT_I18n('product_name').maxlen(255).not_null(),
            GDT_I18nText('product_description'),
            GDT_I18nText('product_long_description'),
            GDT_File('product_image').images().no_delete(True).label('shop_product_image'),
            GDT_MoneyAmount('product_price').not_null().min(0),
            GDT_MoneyAmount('product_old_price').min(0).tooltip('tt_product_old_price'),
            GDT_MoneyAmount('product_cost').min(0),
            GDT_String('product_tax_category').maxlen(64),
            GDT_Bool('product_published').not_null().initial('0'),
            GDT_Bool('product_show_as_new').not_null().initial('0'),
            GDT_Bool('product_catalogue').not_null().initial('1'),
            GDT_Bool('product_packaging').not_null().initial('0'),
            GDT_Bool('product_needs_shipping').not_null().initial('0'),
            GDT_AfterPayment('prod_after_paid'),
            GDT_Decimal('product_width').digits(9, 3).min(0.001),
            GDT_Decimal('product_depth').digits(9, 3).min(0.001),
            GDT_Decimal('product_height').digits(9, 3).min(0.001),
            GDT_String('product_dimension_unit').maxlen(16),
            GDT_Decimal('product_weight').digits(9, 3).min(0),
            GDT_String('product_weight_unit').maxlen(16),
        ]

    def name_column(self):
        return self.table().column('product_name')

    def render_name(self):
        return self.gdo_val('product_name')

    def render_card(self, detailed=False, availability='', add_url=None, add_label='', translations=None):
        """Render the same product in the catalogue or its detailed view."""
        from gdo.shop.ProductImage import product_image
        translations = translations or {}
        name = html(translations.get('product_name', self.gdo_val('product_name')) or '')
        badge = (f'<span class="shop-new-badge">{_NEW_BADGE_STAR}{html(t("shop_product_new"))}</span>'
                 if self.gdo_val('product_show_as_new') == '1' else '')
        current_price = self.gdo_val('product_price')
        price = f'{html(display_price(current_price))} EUR'
        old_price = self.gdo_val('product_old_price')
        if old_price not in (None, '') and Decimal(old_price) > Decimal(current_price):
            old_label = html(t('product_old_price'))
            price = (f'<span class="shop-old-price">{old_label}: '
                     f'<del>{html(display_price(old_price))} EUR</del></span> {price}')
        image = product_image(self, zoom=detailed)
        picture = image.render_html() if image else ''
        if not detailed:
            url = html(href('shop', 'product', positional=(self.gdo_val('product_slug'),)))
            return (f'<article class="shop-card"><a class="shop-card-link" href="{url}">'
                    f'{picture}<span class="shop-card-name">{name}</span>{badge}'
                    f'<span class="shop-card-price">{price}</span></a></article>')
        description = html(translations.get('product_description', self.gdo_val('product_description')) or '')
        long_text = translations.get('product_long_description', self.gdo_val('product_long_description'))
        long_description = (f'<p class="shop-detail-long-description">{_render_long_description(long_text)}</p>'
                            if long_text else '')
        status = html(availability)
        action = (f'<a class="shop-detail-buy" href="{html(add_url)}">{html(add_label)}</a>'
                  if add_url else '')
        detail_picture = f'<div class="shop-detail-image">{picture}</div>' if picture else ''
        return (f'<article class="shop-card shop-card-detail">{detail_picture}'
                f'<div class="shop-detail-content"><h1>{name}</h1>{badge}'
                f'<p class="shop-detail-description">{description}</p>'
                f'<p class="shop-card-price">{price}</p><p class="shop-detail-status">{status}</p>'
                f'{action}{long_description}</div></article>')
