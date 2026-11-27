from gdo.form.MethodForm import MethodForm


class ShopParamForm(MethodForm):
    """Render declared method parameters on web forms as well as connectors."""

    def gdo_create_form(self, form):
        self.create_default_form_elements(form)
        # Method.parameters() normally initialized these from the route before
        # get_form() calls us. Reuse them so positional values are not lost
        # when MethodForm initializes its form fields again.
        fields = list(self._parameters.values()) if hasattr(self, '_parameters') else self.gdo_parameters()
        form.add_fields(*fields)
