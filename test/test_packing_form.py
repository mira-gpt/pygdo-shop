from unittest.mock import patch

from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.form.GDT_Form import GDT_Form
from gdo.shop.method.packing import packing
from gdo.shop.GDO_ShopPurchase import GDO_ShopPurchase
from gdo.core.GDT_Object import GDT_Object
from gdotest.TestUtil import GDOTestCase


class PackingFormTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)

    def test_web_form_is_staff_only_has_csrf_and_no_text_trigger(self):
        self.assertEqual('', packing.gdo_trigger())
        self.assertEqual('staff', packing.gdo_user_permission(None))
        with patch.object(Application, 'IS_HTTP', True):
            form = GDT_Form()
            packing().gdo_create_form(form)
        self.assertIsNotNone(form.get_field('csrf'))
        self.assertIsNotNone(form.get_field('request_key'))
        self.assertEqual(5, len(form.actions().get_fields()))

    def test_package_must_belong_to_displayed_order(self):
        from unittest.mock import MagicMock
        method = packing()
        order = MagicMock()
        order.get_id.return_value = '1'
        method.param_value = MagicMock(return_value=order)
        package = MagicMock()
        package.gdo_val.return_value = '2'
        with self.assertRaises(ValueError):
            method._ensure_package_order(package)

    def test_selector_uses_order_warehouse_availability(self):
        from unittest.mock import MagicMock
        method = packing()
        order = MagicMock()
        parameter = MagicMock()
        parameter.get_value.return_value = order
        method._parameters = {'order': parameter}
        with patch.object(Application, 'IS_HTTP', True), \
                patch('gdo.shop.method.packing.PackingService.package_options', return_value={'7': 'Box (available: 2)'}) as options:
            form = GDT_Form()
            method.gdo_create_form(form)
        self.assertEqual('Box (available: 2)', form.get_field('package_product').init_choices()['7'])
        self.assertIs(order, options.call_args.args[0])

    def test_package_option_escapes_product_name(self):
        from unittest.mock import MagicMock
        method = packing()
        order = MagicMock()
        parameter = MagicMock()
        parameter.get_value.return_value = order
        method._parameters = {'order': parameter}
        with patch.object(Application, 'IS_HTTP', True), \
                patch('gdo.shop.method.packing.PackingService.package_options',
                      return_value={'7': '<script>bad</script> (available: 2)'}):
            form = GDT_Form()
            method.gdo_create_form(form)
        option = form.get_field('package_product').init_choices()['7']
        self.assertNotIn('<script>', option)
        self.assertIn('&lt;script&gt;', option)

    def test_object_reference_display_escapes_product_name(self):
        from unittest.mock import MagicMock
        product = MagicMock()
        product.render_name.return_value = '<img src=x onerror=alert(1)>'
        field = GDT_Object('product')
        with patch.object(field, 'get_value', return_value=product):
            value = field.html_value()
        self.assertNotIn('<img', value)
        self.assertIn('&lt;img', value)

    def test_delivery_address_is_escaped_in_staff_view(self):
        from unittest.mock import MagicMock
        method = packing()
        order = MagicMock()
        order.get_id.return_value = '1'
        purchase = MagicMock(spec=GDO_ShopPurchase)
        purchase.gdo_value.return_value = {'tax_context': {'shipping_address': '<script>bad</script>'}}
        order.get_item.return_value = purchase
        method.param_value = MagicMock(return_value=order)
        method.get_form = MagicMock(return_value=GDT_Form())
        with patch.object(packing, 'summary', return_value='No parcels'):
            panel = method.render_page()
        html = panel.get_fields()[0].render_html()
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
