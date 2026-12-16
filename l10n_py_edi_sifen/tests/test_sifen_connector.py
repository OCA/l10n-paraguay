# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestSIFENConnector(TransactionCase):
    """Test SIFEN connector model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.company.write(
            {
                "l10n_py_ruc": "80012345",
            }
        )
        # Remove any existing connector from demo data
        cls.env["l10n_py.edi.connector"].sudo().search(
            [("company_id", "=", cls.company.id)]
        ).unlink()

    def test_create_sifen_connector(self):
        """Test creating a SIFEN connector."""
        connector = self.env["l10n_py.edi.connector"].create(
            {
                "name": "SIFEN Test",
                "company_id": self.company.id,
                "provider_type": "sifen",
                "environment": "test",
            }
        )
        self.assertEqual(connector.provider_type, "sifen")
        self.assertEqual(connector.environment, "test")

    @mute_logger("odoo.sql_db")
    def test_company_unique_constraint(self):
        """Test that only one connector per company is allowed."""
        # Ensure a connector exists for the company
        existing = (
            self.env["l10n_py.edi.connector"]
            .sudo()
            .search([("company_id", "=", self.company.id)])
        )
        if not existing:
            self.env["l10n_py.edi.connector"].create(
                {
                    "name": "Connector 1",
                    "company_id": self.company.id,
                    "provider_type": "sifen",
                    "environment": "test",
                }
            )
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env["l10n_py.edi.connector"].create(
                {
                    "name": "Connector 2",
                    "company_id": self.company.id,
                    "provider_type": "sifen",
                    "environment": "test",
                }
            )

    @patch(
        "odoo.addons.l10n_py_edi_sifen.models.edi_connector"
        ".EDIConnector._sifen_get_consulta"
    )
    def test_test_connection(self, mock_consulta):
        """Test test_connection returns notification action."""
        mock_instance = mock_consulta.return_value
        mock_instance.consultar_ruc.return_value = True
        mock_instance.cleanup.return_value = None

        connector = self.env["l10n_py.edi.connector"].create(
            {
                "name": "SIFEN Test",
                "company_id": self.company.id,
                "provider_type": "sifen",
                "environment": "test",
            }
        )
        result = connector.test_connection()
        self.assertEqual(result["type"], "ir.actions.client")
        self.assertEqual(result["tag"], "display_notification")

    def _sifen_connector(self):
        return self.env["l10n_py.edi.connector"].create(
            {
                "name": "SIFEN Consulta",
                "company_id": self.company.id,
                "provider_type": "sifen",
                "environment": "test",
            }
        )

    @patch(
        "odoo.addons.l10n_py_edi_sifen.models.edi_connector"
        ".EDIConnector._sifen_get_consulta"
    )
    def test_check_status_reads_consulta_de_response(self, mock_consulta):
        """consultar_de returns REnviConsDeResponse, not rProtDe."""
        from pysifen.de.bindings.v150.ws_si_cons_de_v141 import REnviConsDeResponse

        cdc = "01800695631001001000000612024112917595714694"
        response = REnviConsDeResponse(
            dFecProc="2024-11-29T18:00:00-03:00",
            dCodRes="0422",
            dMsgRes="CDC encontrado",
            xContenDE=(
                "<rContDe>"
                f"<rDE><DE Id='{cdc}'/></rDE>"
                "<dProtAut>1234567890</dProtAut>"
                "</rContDe>"
            ),
        )
        mock_instance = mock_consulta.return_value
        mock_instance.consultar_de.return_value = response
        mock_instance.cleanup.return_value = None

        result = self._sifen_connector().check_status(cdc)
        mock_instance.consultar_de.assert_called_once_with(cdc)
        self.assertTrue(result["success"])
        self.assertEqual(result["result"]["status"], "Aprobado")
        self.assertEqual(result["result"]["protocol"], "1234567890")
        self.assertEqual(result["result"]["code"], "0422")

    @patch(
        "odoo.addons.l10n_py_edi_sifen.models.edi_connector"
        ".EDIConnector._sifen_get_consulta"
    )
    def test_check_status_ignores_reception_rprot_de(self, mock_consulta):
        """A reception-shaped object (rProtDe only) is not a consulta DE."""

        class _Reception:
            def __init__(self):
                self.rProtDe = type("Prot", (), {"dEstRes": "Aprobado"})()

        cdc = "01800695631001001000000612024112917595714694"
        mock_instance = mock_consulta.return_value
        mock_instance.consultar_de.return_value = _Reception()
        mock_instance.cleanup.return_value = None

        result = self._sifen_connector().check_status(cdc)
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "Sin respuesta del SIFEN")
        self.assertNotIn("status", result.get("result") or {})

    @patch(
        "odoo.addons.l10n_py_edi_sifen.models.edi_connector"
        ".EDIConnector._sifen_get_consulta"
    )
    def test_check_status_missing_cdc_has_no_protocol(self, mock_consulta):
        from pysifen.de.bindings.v150.ws_si_cons_de_v141 import REnviConsDeResponse

        cdc = "01800695631001001000000612024112917595714694"
        mock_instance = mock_consulta.return_value
        mock_instance.consultar_de.return_value = REnviConsDeResponse(
            dFecProc="2024-11-29T18:00:00-03:00",
            dCodRes="0420",
            dMsgRes="CDC inexistente",
            xContenDE=None,
        )
        mock_instance.cleanup.return_value = None

        result = self._sifen_connector().check_status(cdc)
        self.assertFalse(result["success"])
        self.assertEqual(result["result"]["code"], "0420")
        self.assertFalse(result["result"]["protocol"])
        self.assertEqual(result["result"]["status"], "Rechazado")
