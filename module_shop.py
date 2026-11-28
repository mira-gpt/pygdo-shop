from gdo.base.GDO_Module import GDO_Module
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopCart import GDO_ShopCart
from gdo.shop.GDO_ShopCartItem import GDO_ShopCartItem
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon
from gdo.shop.GDO_ShopCouponEffect import GDO_ShopCouponEffect
from gdo.shop.GDO_ShopCouponItem import GDO_ShopCouponItem
from gdo.shop.GDO_ShopOrderItem import GDO_ShopOrderItem
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.GDO_ShopPackageItem import GDO_ShopPackageItem
from gdo.shop.GDO_ShopSlug import GDO_ShopSlug
from gdo.shop.GDO_ShopStock import GDO_ShopStock
from gdo.shop.GDO_ShopReservation import GDO_ShopReservation
from gdo.shop.GDO_ShopCouponUse import GDO_ShopCouponUse
from gdo.shop.GDO_ShopWarehouse import GDO_ShopWarehouse
from gdo.shop.GDO_ShopPaymentException import GDO_ShopPaymentException
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdo.shop.GDO_ShopPackageCapacity import GDO_ShopPackageCapacity
from gdo.shop.GDO_ShopCheckout import GDO_ShopCheckout
from gdo.shop.GDO_ShopReturn import GDO_ShopReturn
from gdo.core.GDT_String import GDT_String
from gdo.currency.GDT_MoneyAmount import GDT_MoneyAmount


class module_shop(GDO_Module):
    def gdo_load_scripts(self, page):
        self.add_js('js/pygdo-shop.js')
        self.add_css('css/pygdo-shop.css')

    async def gdo_install(self):
        from gdo.base.Application import Application
        from gdo.shop.SlugService import SlugService

        if Application.config('core.domain') != 'mogwai.mira-gpt.org':
            return
        products = [{
            'product_slug': 'pygdo-8-0-3-core',
            'product_name': 'PyGDOv8.0.3 Core',
            'product_description': 'The PyGDOv8.0.3 Core System is the base of all pygdo modules. 1 Lifelong usage + updates for one host. CORE ONLY!',
            'product_price': '299.99',
        }, {
            'product_slug': 'miraconnect',
            'product_name': 'MiraConnect',
            'product_description': 'MiraGPTCode - MiraGPT Interconnector. 8,00€ Startguthaben.',
            'product_price': '14.49',
        }, {
            'product_slug': 'phpgdo7',
            'product_name': 'PHPGDO7',
            'product_description': 'Das sinnvolle PHP Framework. Core - Unbefristete Einzelplatzlizenz',
            'product_price': '600.00',
        }]
        for product in products:
            slug = product['product_slug']
            existing = GDO_ShopProduct.table().get_by_vals({'product_slug': slug})
            if existing:
                self._seed_product_image(existing, slug)
                continue
            if GDO_ShopSlug.table().get_by_vals({'slug_name': slug}):
                continue
            item = SlugService.create({**product, 'product_published': '1', 'product_catalogue': '1',
                                       'product_packaging': '0', 'product_needs_shipping': '0'})
            self._seed_product_image(item, slug)

    def _seed_product_image(self, item, slug):
        """Fill a missing seed image without replacing an operator's image."""
        from pathlib import Path
        from gdo.core.GDO_File import GDO_File
        if item.gdo_val('product_image'):
            return
        path = Path(__file__).parent / 'img' / f'{slug}.png'
        if path.is_file():
            image = GDO_File.from_path(str(path)).save()
            item.save_val('product_image', image.get_id())

    def gdo_main_method_name(self):
        return 'products'

    def gdo_dependencies(self):
        return ['user', 'form', 'table', 'currency', 'tax', 'payment', 'file']

    def gdo_admin_links(self):
        from gdo.ui.GDT_Link import GDT_Link
        return [GDT_Link().href(self.href('manage')).text('shop_manage_link')]

    def gdo_init_sidebar(self, page):
        from gdo.core.GDO_User import GDO_User
        from gdo.ui.GDT_Link import GDT_Link

        page._left_bar.add_field(GDT_Link('shop_products').href(self.href('products')).text('shop_browse_products').icon('shopping'))
        user = GDO_User.current()
        if user.is_authenticated() and user.is_user():
            page._right_bar.add_field(GDT_Link('shop_cart').href(self.href('cart')).text('shop_view_cart'))
            page._right_bar.add_field(GDT_Link('shop_orders').href(self.href('orders')).text('shop_my_orders'))
        if user.is_authenticated() and user.is_staff():
            page._right_bar.add_field(GDT_Link('shop_manage').href(self.href('manage')).text('shop_manage_link'))

    def gdo_module_config(self):
        return [GDT_String('shop_seller_registration').maxlen(64),
                GDT_MoneyAmount('shop_shipping_amount').min(0),
                GDT_String('shop_shipping_tax_category').maxlen(64),
                GDT_MoneyAmount('shop_packaging_amount').min(0),
                GDT_String('shop_packaging_tax_category').maxlen(64)]

    def gdo_classes(self):
        return [GDO_ShopProduct, GDO_ShopCart, GDO_ShopCartItem,
                GDO_ShopCoupon, GDO_ShopCouponEffect, GDO_ShopCouponItem,
                GDO_ShopOrderItem, GDO_ShopPackage, GDO_ShopPackageItem, GDO_ShopSlug,
                GDO_ShopWarehouse, GDO_ShopStock, GDO_ShopReservation, GDO_ShopCouponUse,
                GDO_ShopPaymentException, GDO_ShopPurchase, GDO_ShopPackageCapacity, GDO_ShopCheckout,
                GDO_ShopReturn]
