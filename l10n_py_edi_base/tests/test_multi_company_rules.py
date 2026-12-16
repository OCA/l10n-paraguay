from datetime import date, timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install", "l10n_py")
class TestEdiMultiCompanyRules(TransactionCase):
    def test_rules_exist(self):
        for xmlid in (
            "rule_l10n_py_edi_connector_multi_company",
            "rule_l10n_py_edi_log_multi_company",
            "rule_l10n_py_number_inutilization_multi_company",
            "rule_l10n_py_transport_multi_company",
            "rule_l10n_py_transport_vehicle_multi_company",
            "rule_l10n_py_transport_delivery_multi_company",
        ):
            self.env.ref(f"l10n_py_edi_base.{xmlid}")

    def _other_company_user(self):
        company_b = self.env["res.company"].create({"name": "EDI Other Company"})
        return new_test_user(
            self.env,
            login="edi_other_company",
            groups="account.group_account_manager",
            company_id=company_b.id,
            company_ids=[(6, 0, [company_b.id])],
        )

    def test_other_company_cannot_read_log(self):
        user_b = self._other_company_user()
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "MC"}).id,
                "company_id": self.env.company.id,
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
        with self.assertRaises(AccessError):
            log.with_user(user_b).read(["operation_type"])

        orphan = self.env["l10n_py.edi.log"].create(
            {
                "operation_type": "validate",
                "provider": "local",
            }
        )
        self.assertEqual(orphan.company_id, self.env.company)
        with self.assertRaises(AccessError):
            orphan.with_user(user_b).read(["operation_type"])

    def test_log_without_company_is_hidden(self):
        user_a = new_test_user(
            self.env,
            login="edi_same_company",
            groups="account.group_account_manager",
            company_id=self.env.company.id,
            company_ids=[(6, 0, [self.env.company.id])],
        )
        log = self.env["l10n_py.edi.log"].create(
            {"operation_type": "validate", "provider": "local"}
        )
        self.env.cr.execute(
            "UPDATE l10n_py_edi_log SET company_id = NULL WHERE id = %s",
            (log.id,),
        )
        log.invalidate_recordset()
        with self.assertRaises(AccessError):
            log.with_user(user_a).read(["operation_type"])

    def test_other_company_cannot_read_inutilization(self):
        user_b = self._other_company_user()
        country_py = self.env.ref("base.py")
        doc_type = self.env["l10n_latam.document.type"].search(
            [("country_id", "=", country_py.id), ("code", "=", "1")],
            limit=1,
        )
        if not doc_type:
            doc_type = self.env["l10n_latam.document.type"].create(
                {
                    "name": "Factura",
                    "code": "1",
                    "country_id": country_py.id,
                    "internal_type": "invoice",
                }
            )
        today = date.today()
        authorization = self.env["account.authorization"].create(
            {
                "name": "99887766",
                "date_from": today - timedelta(days=30),
                "date_to": today + timedelta(days=335),
                "invoice_number_from": 1,
                "invoice_number_to": 1000,
                "establishment": "001",
                "expedition_point": "001",
                "l10n_latam_document_type_id": doc_type.id,
                "company_id": self.env.company.id,
            }
        )
        inut = self.env["l10n_py.number.inutilization"].create(
            {
                "authorization_id": authorization.id,
                "number_from": 1,
                "number_to": 5,
                "motive": "Salto de numeración",
            }
        )
        self.assertEqual(inut.company_id, self.env.company)
        with self.assertRaises(AccessError):
            inut.with_user(user_b).read(["motive"])

    def test_other_company_cannot_read_transport_lines(self):
        user_b = self._other_company_user()
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.env["res.partner"].create({"name": "MC Tr"}).id,
                "company_id": self.env.company.id,
            }
        )
        transport = self.env["l10n_py.transport"].create(
            {"move_id": invoice.id, "transport_mode": "1"}
        )
        vehicle = self.env["l10n_py.transport.vehicle"].create(
            {
                "transport_id": transport.id,
                "vehicle_type": "Camion",
                "brand": "Marca",
                "plate_number": "ABC123",
            }
        )
        delivery = self.env["l10n_py.transport.delivery"].create(
            {
                "transport_id": transport.id,
                "address": "Ruta 2",
                "department": 1,
                "city": 1,
            }
        )
        with self.assertRaises(AccessError):
            vehicle.with_user(user_b).read(["plate_number"])
        with self.assertRaises(AccessError):
            delivery.with_user(user_b).read(["address"])
