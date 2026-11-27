from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.method.coupon_crud import coupon_crud
from gdo.shop.method.coupon_effect_set import coupon_effect_set
from gdo.shop.method.coupon_item_set import coupon_item_set
from gdo.shop.method.coupon_entry_remove import coupon_entry_remove
from gdotest.TestUtil import GDOTestCase
from gdo.base.Application import Application
from gdo.base.Cache import Cache
from gdo.base.Render import Mode
from gdo.form.GDT_Form import GDT_Form
from unittest.mock import MagicMock, patch


class CouponAdminTest(GDOTestCase):
    def setUp(self):
        Cache.init()
        Application.mode(Mode.render_cli)

    def test_coupon_dates_and_status(self):
        values = {'coupon_code': 'WELCOME', 'coupon_enabled': '1', 'coupon_limit': '1',
                  'coupon_starts': '2026-01-01 00:00:00', 'coupon_ends': '2027-01-01 00:00:00'}
        self.assertEqual('1', CouponAdminService.validate_coupon(values)['coupon_limit'])
        for update in ({'coupon_starts': 'bad'}, {'coupon_ends': '2025-01-01 00:00:00'},
                       {'coupon_code': "' OR 1=1"}, {'coupon_limit': '-1'}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                CouponAdminService.validate_coupon(values | update)

    def test_management_methods_are_staff_only(self):
        for cls in (coupon_crud, coupon_effect_set, coupon_item_set, coupon_entry_remove):
            self.assertEqual('staff', cls.gdo_user_permission(None))
            self.assertFalse(cls.gdo_in_channels(None))
        self.assertFalse(coupon_crud.feature_delete(None))

    def test_invalid_effects_and_rewards_rejected_before_db(self):
        for args in ((1, 0, 'percent', '101'), (1, 0, 'fixed', '0.001'), (1, 0, 'fixed', 'NaN')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                CouponAdminService.set_effect(*args)
        for price in ('-1', 'NaN', '0.001'):
            with self.subTest(price=price), self.assertRaises(ValueError):
                CouponAdminService.set_reward(1, 2, 1, price)

    def test_effect_form_renders_inputs_and_csrf(self):
        with patch.object(Application, 'IS_HTTP', True):
            form = GDT_Form()
            coupon_effect_set().gdo_create_form(form)
        for name in ('csrf', 'coupon', 'position', 'kind', 'value'):
            self.assertIsNotNone(form.get_field(name), name)

    def test_removal_link_only_prefills_form_without_mutation(self):
        method = coupon_entry_remove()
        method._raw_args.pargs = ['12', 'effect', '5']
        with patch.object(Application, 'IS_HTTP', True), \
                patch.object(Application, 'current_href', return_value='/shop.coupon_entry_remove.html'), \
                patch('gdo.shop.method.coupon_entry_remove.CouponAdminService.remove') as remove:
            result = method.gdo_execute()
        self.assertIsInstance(result, GDT_Form)
        self.assertEqual('12', result.get_field('coupon').get_val())
        self.assertEqual('effect', result.get_field('kind').get_val())
        self.assertEqual('5', result.get_field('entry').get_val())
        remove.assert_not_called()

    def test_removal_post_checks_csrf(self):
        user, coupon = MagicMock(), MagicMock()
        user.is_authenticated.return_value = True
        coupon.get_id.return_value = '12'
        for token, allowed in [('bad', False), ('valid', True)]:
            with self.subTest(token=token):
                method = coupon_entry_remove()
                method._env_user = user
                method.param_value = MagicMock(return_value=coupon)
                method.err, method.reply = MagicMock(), MagicMock()
                method._raw_args.pargs = ['12', 'effect', '5']
                method.input('submit', '1').input('csrf', token)
                with patch.object(Application, 'IS_HTTP', True), \
                        patch.object(Application, 'current_href', return_value='/shop.coupon_entry_remove.html'), \
                        patch.object(Application, 'is_unit_test', return_value=False), \
                        patch.object(Application, 'is_html', return_value=True), \
                        patch.object(Application, 'status'), \
                        patch('gdo.form.GDT_CSRF.GDO_User.current', return_value=user), \
                        patch('gdo.form.GDT_CSRF.Cache.get', return_value=['valid']), \
                        patch('gdo.form.GDT_CSRF.Cache.set'), \
                        patch('gdo.core.GDT_Object.GDT_Object.validate', return_value=True), \
                        patch('gdo.shop.method.coupon_entry_remove.CouponAdminService.remove') as remove:
                    method.gdo_execute()
                if allowed:
                    remove.assert_called_once_with('12', 5, 'effect')
                else:
                    remove.assert_not_called()
