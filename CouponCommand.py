from gdo.base.Application import Application
from gdo.base.Method import Method
from gdo.core.GDT_String import GDT_String


class CouponCommand(Method):
    def gdo_connectors(self):
        return 'bash,cli,tcp,irc,telegram,discord,ws,android'

    def gdo_in_channels(self):
        return False

    def gdo_needs_authentication(self):
        return True

    def gdo_transactional(self):
        return False

    def gdo_parameters(self):
        return [GDT_String('code').ascii().maxlen(64).not_null().positional()]

    def gdo_execute(self):
        # Recheck the current user and private route even after token login.
        with self.without_permission_cache():
            if not self.has_permission(self._env_user, display_error=False):
                return self.err('err_permissions')
        db = Application.db()
        if db.is_in_transaction():
            raise RuntimeError('Coupon command requires its own transaction')
        db.begin()
        try:
            result = self.apply(self._env_user, self.param_val('code'))
            db.commit()
        except ValueError:
            db.rollback()
            return self.err('shop_coupon_unavailable')
        except BaseException:
            db.rollback()
            raise
        return result
