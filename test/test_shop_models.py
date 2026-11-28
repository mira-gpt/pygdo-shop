from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.shop.GDO_ShopProduct import GDO_ShopProduct
from gdo.shop.GDO_ShopPackage import GDO_ShopPackage
from gdo.shop.method.product_crud import product_crud
from gdo.shop.method.warehouse_crud import warehouse_crud
from gdo.shop.module_shop import module_shop
from unittest.mock import MagicMock, patch


class ShopModelTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)

    def test_product_fields_and_default_visibility(self):
        product = GDO_ShopProduct.blank()
        self.assertEqual('0', product.column('product_published').get_val())
        self.assertEqual('1', product.column('product_catalogue').get_val())
        self.assertEqual('0', product.column('product_packaging').get_val())
        self.assertFalse(product.column('product_cost').is_not_null())
        self.assertFalse(GDO_ShopPackage.blank().column('package_cost').is_not_null())

    def test_crud_is_staff_only_and_never_deletes(self):
        method = product_crud()
        self.assertEqual('staff', method.gdo_user_permission())
        self.assertFalse(method.feature_delete())
        product = GDO_ShopProduct.blank()
        with patch.object(method, 'crud_gdo', return_value=None):
            self.assertIn('product_slug', [field.get_name() for field in method.gdo_form_fields(product)])
        with patch.object(method, 'crud_gdo', return_value=product):
            self.assertNotIn('product_slug', [field.get_name() for field in method.gdo_form_fields(product)])

    def test_warehouse_can_be_renamed_but_not_deactivated_through_editor(self):
        method = warehouse_crud()
        table = MagicMock()
        table.column.side_effect = lambda name: name
        with patch.object(method, 'crud_gdo', return_value=None):
            self.assertEqual(['warehouse_name'], method.gdo_form_fields(table))
        with patch.object(method, 'crud_gdo', return_value=object()):
            self.assertEqual(['warehouse_name'], method.gdo_form_fields(table))
        self.assertTrue(method.feature_update())
        self.assertFalse(method.feature_delete())

    def test_module_registers_cart_and_product(self):
        classes = module_shop().gdo_classes()
        self.assertEqual('products', module_shop().gdo_main_method_name())
        self.assertIn('table', module_shop().gdo_dependencies())
        self.assertEqual(19, len(classes))
        for cls in classes:
            self.assertTrue(cls.table().gdo_columns())

    def test_sidebar_exposes_catalogue_and_gates_customer_and_staff_links(self):
        for authenticated, staff, expected_right in [(False, False, 0), (True, False, 2), (True, True, 3)]:
            with self.subTest(authenticated=authenticated, staff=staff):
                page = MagicMock()
                user = MagicMock()
                user.is_authenticated.return_value = authenticated
                user.is_user.return_value = authenticated
                user.is_staff.return_value = staff
                module = module_shop()
                with patch('gdo.core.GDO_User.GDO_User.current', return_value=user), \
                        patch.object(module, 'href', return_value='/shop'):
                    module.gdo_init_sidebar(page)
                self.assertEqual(1, page._left_bar.add_field.call_count)
                self.assertEqual('shopping', page._left_bar.add_field.call_args.args[0]._icon_name)
                self.assertEqual(expected_right, page._right_bar.add_field.call_count)

    def test_admin_dashboard_link(self):
        module = module_shop()
        with patch.object(module, 'href', return_value='/shop.manage.html') as href:
            links = module.gdo_admin_links()
        href.assert_called_once_with('manage')
        self.assertEqual(1, len(links))
        self.assertEqual('/shop.manage.html', links[0]._href)
        self.assertEqual('shop_manage_link', links[0]._text_key)
