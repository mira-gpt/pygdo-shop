from datetime import datetime, timezone

from gdo.core.GDT_Object import GDT_Object
from gdo.core.GDT_String import GDT_String
from gdo.message.GDT_HTML import GDT_HTML
from gdo.shop.GDO_ShopReturn import GDO_ShopReturn
from gdo.shop.ReturnService import ReturnService
from gdo.shop.ShopParamForm import ShopParamForm


class RefundSummary(GDT_HTML):
    def render_form(self):
        return self.render_html()


class refund_record(ShopParamForm):
    """Record a staff-confirmed external refund; no provider call is made."""

    def gdo_user_permission(self):
        return 'staff'

    def gdo_in_channels(self):
        return False

    def gdo_parameters(self):
        return [GDT_Object('return').table(GDO_ShopReturn.table()).not_null().positional(),
                GDT_String('reference').ascii().maxlen(64).not_null().positional()]

    def gdo_create_form(self, form):
        form.text('shop_refund_record_warning')
        parameter = getattr(self, '_parameters', {}).get('return')
        record = parameter.get_value() if parameter else None
        if record:
            summary = (f"Return {record.get_id()} · order {record.gdo_val('return_order')} · "
                       f"line {record.gdo_val('return_line')} · quantity {record.gdo_val('return_quantity')} · "
                       f"credit EUR {record.gdo_val('return_net')} net + EUR {record.gdo_val('return_tax')} tax · "
                       f"state {record.gdo_val('return_state')}")
            form.add_field(RefundSummary().text(summary))
        super().gdo_create_form(form)

    def form_submitted(self):
        try:
            ReturnService.record_external_refund(self.param_value('return').get_id(), self._env_user.get_id(),
                                                 self.param_val('reference'), datetime.now(timezone.utc))
        except ValueError:
            return self.err('shop_refund_record_invalid')
        return self.reply('shop_refund_recorded')
