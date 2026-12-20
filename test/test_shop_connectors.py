from importlib import import_module
from pkgutil import iter_modules
from unittest import TestCase
from unittest.mock import Mock, patch

from gdo.base.Application import Application
from gdo.base.Render import Mode
from gdo.core.method.help import help
from gdo.shop import method as shop_methods
from gdo.shop.method.checkout import checkout
from gdo.shop.method.coupon_create import coupon_create
from gdo.shop.method.coupon_redeem import coupon_redeem
from gdo.shop.module_shop import module_shop


class ShopConnectorsTest(TestCase):
    def setUp(self):
        self.enterContext(patch.object(Application, 'get_mode', return_value=Mode.render_cli))

    def test_only_private_coupon_commands_use_text_connectors(self):
        module = module_shop()
        server = Mock()
        for entry in iter_modules(shop_methods.__path__):
            klass = getattr(import_module(f'{shop_methods.__name__}.{entry.name}'), entry.name)
            method = klass().module(module)
            method._env_server = server
            command = entry.name in ('coupon_create', 'coupon_redeem')
            if command:
                self.assertFalse(method.gdo_in_channels())
                self.assertTrue(method.gdo_needs_authentication())
                self.assertEqual(entry.name.replace('_', '.'), method.gdo_trigger())
            for name in ('web', 'ws', 'irc', 'telegram', 'bash'):
                with self.subTest(method=entry.name, connector=name):
                    server.get_connector.return_value.get_name.return_value = name
                    self.assertEqual(name != 'web' if command else name == 'web', method.allows_connector())

    def test_coupon_permissions(self):
        user = Mock()
        user.is_system.return_value = False
        user.get_user_type.return_value = 'member'
        for method in (coupon_create(), coupon_redeem()):
            method._env_user = user
            method._env_server = Mock()
            method._env_server.get_connector.return_value.get_name.return_value = 'irc'
            method._disabled_in_server = Mock(return_value=False)
            method.err = Mock()
            with patch('gdo.core.GDO_Permission.GDO_Permission.has_permission', return_value=True) as permission, \
                    patch.dict(method.CACHE, {type(method): {user: True}}), patch.object(Application, 'db') as db:
                method._env_channel = Mock()
                method.gdo_execute()
                method.err.assert_called_once_with('err_permissions')
                db.assert_not_called()
                method._env_channel = None
                with method.without_permission_cache():
                    user.is_authenticated.return_value = False
                    self.assertFalse(method.has_permission(user, False))
                    user.is_authenticated.return_value = True
                    self.assertTrue(method.has_permission(user, False))
                    permission.return_value = False
                    self.assertEqual(isinstance(method, coupon_redeem), method.has_permission(user, False))
        self.assertEqual('owner', coupon_create().gdo_user_permission())
        self.assertEqual('member', coupon_redeem().gdo_user_type())

    def test_web_permission_cache_does_not_authorize_text_checkout(self):
        method = checkout()
        user = Mock()
        method._env_server = Mock()
        method._env_server.get_connector.return_value.get_name.return_value = 'ws'
        with patch.object(checkout, 'gdo_module', return_value=module_shop()), \
             patch.dict(checkout.CACHE, {checkout: {user: True}}):
            self.assertFalse(method.has_permission(user, display_error=False))

    def test_token_does_not_authorize_text_checkout(self):
        method = checkout().module(module_shop())
        method._env_server = Mock()
        method._env_server.get_connector.return_value.get_name.return_value = 'ws'
        method._env_user = Mock(is_authenticated=Mock(return_value=False))
        method._raw_args = Mock()
        method._raw_args.get_val.return_value = ('test-token',)
        with patch.object(method, 'validate_auth_token', return_value='1'), \
             patch.object(method, 'err_connector_not_supported', return_value=False) as denied:
            self.assertFalse(method._prepare_nested_permissions(method))
            denied.assert_called_once_with()

    def test_shop_is_absent_from_general_and_targeted_text_help(self):
        module = module_shop()
        method = checkout().module(module)
        command = help()
        command._env_server = Mock()
        command._env_server.get_connector.return_value.get_name.return_value = 'ws'
        command._env_user = Mock()
        command._env_session = None
        command.param_value = Mock(return_value=False)
        command.err = Mock()
        loader = Mock(_methods={'shop.checkout': lambda: method})
        loader.get_method.return_value = method
        with patch.object(checkout, 'gdo_module', return_value=module), \
             patch('gdo.core.method.help.ModuleLoader.instance', return_value=loader), \
             patch.object(method, 'has_permission') as permissions, \
             patch.object(method, 'render_cli_usage') as usage:
            command.show_all_commands()
            permissions.assert_not_called()
            command.show_help_for('shop.checkout')
            command.err.assert_called_once()
            usage.assert_not_called()
