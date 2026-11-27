from gdo.base.Application import Application
from gdo.form.MethodCrud import MethodCrud
from gdo.shop.CouponAdminService import CouponAdminService
from gdo.shop.GDO_ShopCoupon import GDO_ShopCoupon


class coupon_crud(MethodCrud):
    def gdo_user_permission(self):
        return 'staff'

    def gdo_method_hidden(self):
        return True

    def gdo_in_channels(self):
        return False

    def gdo_table(self):
        return GDO_ShopCoupon.table()

    def feature_delete(self):
        return False

    def on_create(self):
        try:
            values = CouponAdminService.validate_coupon(self.form_values())
        except ValueError:
            return self.err('shop_coupon_admin_invalid')
        coupon = self.gdo_table().blank(values).insert()
        self.msg('msg_crud_created', (coupon.render_class_name(), coupon.render_name()))
        return self.get_form()

    def on_update(self):
        try:
            values = CouponAdminService.validate_coupon(self.form_values())
            coupon_id = int(self.crud_gdo().get_id())
        except (ValueError, AttributeError):
            return self.err('shop_coupon_admin_invalid')
        db = Application.db()
        owns = not db.is_in_transaction()
        if owns:
            db.begin()
        try:
            coupon = CouponAdminService._coupon(coupon_id)
            coupon.save_vals(values)
            if owns:
                db.commit()
        except BaseException:
            if owns:
                db.rollback()
            raise
        self.msg('msg_crud_updated', (coupon.render_class_name(), coupon.render_name()))
        return self.get_form()
