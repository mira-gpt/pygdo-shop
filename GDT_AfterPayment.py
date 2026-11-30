import json
import re

from gdo.base.Application import Application
from gdo.base.ModuleLoader import ModuleLoader
from gdo.core.GDT_JSON import GDT_JSON


class GDT_AfterPayment(GDT_JSON):
    """Optional JSON dispatch to a trusted, enabled module's fulfilment handler."""

    MAX_LENGTH = 2048

    def __init__(self, name):
        super().__init__(name)
        self.maxlen(self.MAX_LENGTH)

    def val(self, val):
        if isinstance(val, list):
            val = val[0] if val else None
        return super().val(None if isinstance(val, str) and not val.strip() else val)

    def validate(self, val):
        if not super().validate(val):
            return False
        try:
            self.prepare(val)
        except ValueError:
            return self.error('err_shop_after_payment')
        return True

    @classmethod
    def _resolve(cls, config):
        if config is None or config == '':
            return None, None
        if isinstance(config, str):
            if len(config) > cls.MAX_LENGTH:
                raise ValueError('After-payment JSON is too long')
            config = json.loads(config)
        if not isinstance(config, dict):
            raise ValueError('After-payment action must be an object')
        action = config.get('action')
        if not isinstance(action, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,47}', action):
            raise ValueError('Invalid after-payment action')
        handlers = []
        for module in ModuleLoader.instance().enabled():
            if provider := getattr(module, 'gdo_shop_after_payment_actions', None):
                if handler := provider().get(action):
                    handlers.append(handler)
        if len(handlers) != 1:
            raise ValueError('After-payment action is unavailable or ambiguous')
        return config, handlers[0]

    @classmethod
    def prepare(cls, config, quantity=None):
        """Validate only; safe to use in the editor, quote and checkout."""
        values, handler = cls._resolve(config)
        return handler.prepare(values, quantity) if handler else None

    @classmethod
    def execute_paid(cls, order, line):
        """Execute a stored order-line action in the verified capture transaction."""
        if not Application.db().is_in_transaction() or order.gdo_val('order_status') != 'pending':
            raise RuntimeError('After-payment action requires a pending order capture transaction')
        if str(line.gdo_val('order_item_order')) != str(order.get_id()):
            raise ValueError('After-payment line belongs to another order')
        values, handler = cls._resolve(line.gdo_val('order_item_after_paid'))
        if handler:
            values = handler.prepare(values, int(line.gdo_val('order_item_quantity')))
            handler.execute_paid(order, line, values)
