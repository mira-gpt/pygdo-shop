from decimal import Decimal

from gdotest.TestUtil import GDOTestCase
from gdo.shop.ReturnService import ReturnService
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.form.GDT_Form import GDT_Form
from gdo.message.GDT_HTML import GDT_HTML
from gdo.shop.method.return_record import return_record
from gdo.shop.method.refund_record import refund_record
from unittest.mock import MagicMock, patch


class ReturnAllocationTest(GDOTestCase):
    def test_cumulative_rounding_preserves_total(self):
        portions = [ReturnService.allocation('10.00', 3, i, 1) for i in range(3)]
        self.assertEqual([Decimal('3.33'), Decimal('3.34'), Decimal('3.33')], portions)
        self.assertEqual(Decimal('10.00'), sum(portions))

    def test_invalid_allocations(self):
        for args in [('1.001', 1, 0, 1), ('-1.00', 1, 0, 1), ('1.00', 1, 1, 1)]:
            with self.assertRaises(ValueError):
                ReturnService.allocation(*args)

    def test_return_form_is_staff_only_and_has_csrf(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        method = return_record()
        self.assertEqual('staff', method.gdo_user_permission())
        self.assertFalse(method.gdo_in_channels())
        with patch.object(Application, 'IS_HTTP', True):
            form = GDT_Form()
            method.gdo_create_form(form)
        self.assertIsNotNone(form.get_field('csrf'))
        self.assertIsNotNone(form.get_field('request_key'))
        self.assertEqual('staff', refund_record().gdo_user_permission())
        self.assertFalse(refund_record().gdo_in_channels())
        with patch.object(Application, 'IS_HTTP', True):
            refund_form = GDT_Form()
            refund_record().gdo_create_form(refund_form)
        self.assertIsNotNone(refund_form.get_field('csrf'))
        self.assertEqual('shop_refund_record_warning', refund_form._text_key)

    def test_refund_record_rejects_invalid_data_without_database_access(self):
        from datetime import datetime, timezone
        with patch('gdo.shop.ReturnService.Application.db') as db:
            for args in [(0, 1, 'ok', datetime.now(timezone.utc)),
                         (1, 1, 'bad reference', datetime.now(timezone.utc)),
                         (1, 1, 'ok', datetime.now())]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    ReturnService.record_external_refund(*args)
            db.assert_not_called()

    def test_refund_form_shows_escaped_return_and_credit(self):
        Cache.init()
        Application.mode(Mode.render_cli)
        record = MagicMock()
        record.get_id.return_value = '7'
        values = {'return_order': '4', 'return_line': '9', 'return_quantity': '2',
                  'return_net': '10.00', 'return_tax': '1.90', 'return_state': '<pending>'}
        record.gdo_val.side_effect = values.__getitem__
        parameter = MagicMock()
        parameter.get_value.return_value = record
        method = refund_record()
        method._parameters = {'return': parameter}
        with patch.object(method, 'create_default_form_elements'), patch.object(GDT_Form, 'add_fields'):
            form = GDT_Form()
            method.gdo_create_form(form)
        summary = next(field.render(Mode.render_form) for field in form.get_fields() if isinstance(field, GDT_HTML))
        self.assertIn('Return 7', summary)
        self.assertIn('EUR 10.00 net + EUR 1.90 tax', summary)
        self.assertIn('&lt;pending&gt;', summary)
        self.assertNotIn('<pending>', summary)

    def test_successful_return_uses_framework_response_signature(self):
        method = return_record()
        order, line = MagicMock(), MagicMock()
        order.get_id.return_value, line.get_id.return_value = '4', '9'
        method.param_value = MagicMock(side_effect=lambda name: {'order': order, 'line': line}[name])
        method.param_val = MagicMock(side_effect=lambda name: {'quantity': '1', 'request_key': 'return-request-01'}[name])
        response, result = MagicMock(), MagicMock()
        result.get_id.return_value = '7'
        result.gdo_val.side_effect = lambda key: {'return_net': '10.00', 'return_tax': '2.00'}[key]
        method.gdt_string = MagicMock(return_value=response)
        with patch('gdo.shop.method.return_record.ReturnService.record', return_value=result):
            method.form_submitted()
        response.return_value.text.assert_called_once_with('shop_return_recorded', ('7', '10.00', '2.00'))
