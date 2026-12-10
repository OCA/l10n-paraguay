from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "l10n_py")
class TestEdiMultiCompanyRules(TransactionCase):
    def test_rules_exist(self):
        for xmlid in (
            "rule_l10n_py_edi_connector_multi_company",
            "rule_l10n_py_edi_log_multi_company",
            "rule_l10n_py_number_inutilization_multi_company",
            "rule_l10n_py_transport_multi_company",
        ):
            self.env.ref(f"l10n_py_edi_base.{xmlid}")

    def test_log_stores_company(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "MC"}).id,
            }
        )
        log = self.env["l10n_py.edi.log"].create(
            {
                "operation_type": "send",
                "provider": "sifen",
                "document_id": invoice.id,
            }
        )
        self.assertEqual(log.company_id, invoice.company_id)
