from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestEconomicActivity(TransactionCase):
    """gActEco is empty unless the company activity code is set."""

    def test_company_form_renders_activity_code(self):
        arch = self.env.ref("l10n_py_edi_base.view_company_form_edi").arch
        self.assertIn("l10n_py_economic_activity_code", arch)

    def test_validate_edi_requires_activity_code(self):
        company = self.env.ref("base.main_company")
        company.l10n_py_ruc = "80009401"
        company.l10n_py_economic_activity_code = False
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "ActEco"}).id,
            }
        )
        with self.assertRaises(UserError) as err:
            invoice._validate_edi_data()
        self.assertIn("actividad económica", str(err.exception))

    def _invoice(self):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "ActEco"}).id,
            }
        )

    def test_validate_edi_requires_activity_description(self):
        company = self.env.ref("base.main_company")
        company.l10n_py_ruc = "80009401"
        company.l10n_py_economic_activity_code = "46900"
        company.l10n_py_economic_activity = "   "
        with self.assertRaises(UserError) as err:
            self._invoice()._validate_edi_data()
        self.assertIn("descripción de la actividad económica", str(err.exception))

    def test_validate_edi_activity_code_max_length(self):
        company = self.env.ref("base.main_company")
        company.l10n_py_ruc = "80009401"
        company.l10n_py_economic_activity_code = "123456789"
        company.l10n_py_economic_activity = "Comercio al por mayor"
        with self.assertRaises(UserError) as err:
            self._invoice()._validate_edi_data()
        self.assertIn("cActEco", str(err.exception))
