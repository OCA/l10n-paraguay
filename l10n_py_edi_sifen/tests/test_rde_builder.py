# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pysifen
from lxml import etree

from odoo.tests.common import TransactionCase, tagged

from odoo.addons.l10n_py_edi_sifen.services.rde_builder import RDeBuilder

_CDC = "01800123456001001000000112025011515158482505"


@tagged("post_install", "-at_install")
class TestRDeBuilder(TransactionCase):
    """Test RDeBuilder without Odoo environment (pure Python)."""

    def _get_sample_invoice_data(self):
        return {
            "tipoDocumento": 1,
            "establecimiento": "001",
            "punto": "001",
            "numero": "0000001",
            "fecha": "2025-01-15T10:30:00",
            "tipoEmision": 1,
            "tipoTransaccion": 1,
            "codigoSeguridadAleatorio": "123456789",
            "moneda": "PYG",
            "cliente": {
                "ruc": "12345678",
                "razonSocial": "Test Customer",
                "nombreFantasia": "Test",
                "direccion": "Calle Test 123",
                "numeroCasa": "123",
            },
            "factura": {"presencia": 1},
            "items": [
                {
                    "codigo": "PROD-001",
                    "descripcion": "Producto Test",
                    "unidadMedida": 77,
                    "cantidad": 2,
                    "precioUnitario": 100000,
                    "ivaTipo": 1,
                    "ivaBase": 100,
                    "iva": 10,
                    "baseGravada": 181818.18,
                    "liquidacionIva": 18181.82,
                },
            ],
            "totales": {
                "totalExento": 0,
                "totalGravado5": 0,
                "totalGravado10": 200000,
                "totalOperacion": 200000,
                "totalIva": 18181.82,
                "liquidacionIva5": 0,
                "liquidacionIva10": 18181.82,
                "baseGravada5": 0,
                "baseGravada10": 181818.18,
                "totalBaseGravada": 181818.18,
            },
            "condicion": {"tipo": 1},
        }

    def _get_sample_company_data(self):
        return {
            "ruc": "80012345",
            "dv": "6",
            "razonSocial": "Empresa Test SA",
            "nombreFantasia": "Empresa Test",
            "actividadEconomica": "Venta al por menor",
            "direccion": "Av. Principal 456",
            "numeroCasa": "456",
            "departamento": 11,
            "distrito": 1,
            "ciudad": "1",
            "telefono": "021555555",
            "email": "test@empresa.com",
        }

    def _build(self, invoice=None, company=None, cdc=_CDC):
        return RDeBuilder(
            invoice if invoice is not None else self._get_sample_invoice_data(),
            company if company is not None else self._get_sample_company_data(),
            cdc,
        ).build()

    @patch("odoo.addons.l10n_py_edi_sifen.services.rde_builder.RDe")
    @patch("odoo.addons.l10n_py_edi_sifen.services.rde_builder.TDe")
    def test_build_creates_rde(self, mock_tde, mock_rde):
        """build() instancia RDe."""
        RDeBuilder(
            self._get_sample_invoice_data(),
            self._get_sample_company_data(),
            "0" * 44,
        ).build()
        mock_rde.assert_called_once()

    def test_build_root(self):
        """El rDE lleva versión, CDC y sistema de facturación."""
        rde = self._build()
        self.assertEqual(rde.dVerFor, 150)
        self.assertEqual(rde.DE.Id, _CDC)
        self.assertEqual(rde.DE.dDVId, _CDC[-1])
        self.assertEqual(rde.DE.dSisFact, 1)

    def test_build_timbrado(self):
        """gTimb refleja establecimiento, punto y número."""
        gtimb = self._build().DE.gTimb
        self.assertEqual(gtimb.iTiDE, 1)
        self.assertEqual(gtimb.dEst, "001")
        self.assertEqual(gtimb.dPunExp, "001")
        self.assertEqual(gtimb.dNumDoc, "0000001")

    def test_build_emisor(self):
        """gEmis toma el RUC y DV de la empresa."""
        emis = self._build().DE.gDatGralOpe.gEmis
        self.assertEqual(emis.dRucEm, "80012345")
        self.assertEqual(emis.dDVEmi, "6")
        self.assertEqual(emis.dNomEmi, "Empresa Test SA")

    def test_build_receptor(self):
        """gDatRec toma los datos del cliente."""
        rec = self._build().DE.gDatGralOpe.gDatRec
        self.assertEqual(rec.dRucRec, "12345678")
        self.assertEqual(rec.dNomRec, "Test Customer")

    def test_build_items(self):
        """gCamItem contiene los ítems de la factura."""
        items = self._build().DE.gDtipDE.gCamItem
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].dCodInt, "PROD-001")
        self.assertEqual(items[0].dDesProSer, "Producto Test")
        self.assertIsNotNone(items[0].gValorItem)
        self.assertIsNotNone(items[0].gCamIVA)

    def test_build_condicion_contado(self):
        """Condición contado (tipo 1)."""
        cond = self._build().DE.gDtipDE.gCamCond
        self.assertEqual(cond.iCondOpe, 1)

    def test_build_condicion_credito(self):
        """Condición crédito (tipo 2) arma gPagCred."""
        data = self._get_sample_invoice_data()
        data["condicion"] = {"tipo": 2, "credito": {"tipo": 1, "plazo": "30 días"}}
        cond = self._build(invoice=data).DE.gDtipDE.gCamCond
        self.assertEqual(cond.iCondOpe, 2)
        self.assertIsNotNone(cond.gPagCred)

    def test_build_gtotsub_separates_exento_and_exonerado(self):
        """Task 7: dSubExe (exento) y dSubExo (exonerado) van separados."""
        data = self._get_sample_invoice_data()
        data["totales"]["totalExento"] = 30000
        data["totales"]["totalExonerado"] = 70000
        gtotsub = self._build(invoice=data).DE.gTotSub
        self.assertEqual(gtotsub.dSubExe, Decimal("30000"))
        self.assertEqual(gtotsub.dSubExo, Decimal("70000"))

    def test_build_gtotsub_defaults_exonerado_to_zero(self):
        """Sin totalExonerado en los datos, dSubExo debe ser 0."""
        gtotsub = self._build().DE.gTotSub
        self.assertEqual(gtotsub.dSubExo, Decimal("0"))

    def test_build_item_exonerado_base_exenta_zero(self):
        """Item exonerado (ivaTipo=2): dBasExe = 0 (NT13, validación 283).

        El monto exonerado fluye solo al total dSubExo; informar dBasExe
        en el ítem genera rechazo 1921."""
        data = self._get_sample_invoice_data()
        data["items"] = [
            {
                "codigo": "P1",
                "descripcion": "Export",
                "unidadMedida": 77,
                "cantidad": 1,
                "precioUnitario": 100000,
                "ivaTipo": 2,
                "iva": 0,
                "ivaBase": 0,
                "baseGravada": 0,
                "liquidacionIva": 0,
            }
        ]
        item = self._build(invoice=data).DE.gDtipDE.gCamItem[0]
        self.assertEqual(int(item.gCamIVA.iAfecIVA), 2)
        self.assertEqual(item.gCamIVA.dBasExe, Decimal("0"))
        self.assertEqual(item.gCamIVA.dTasaIVA, 0)

    def test_build_item_gravado_parcial_base_exenta_formula(self):
        """Gravado parcial (ivaTipo=4): dBasExe por la fórmula oficial
        [100 * EA008 * (100 - E733)] / [10000 + (E734 * E733)]."""
        data = self._get_sample_invoice_data()
        data["items"] = [
            {
                "codigo": "P2",
                "descripcion": "Parcial",
                "unidadMedida": 77,
                "cantidad": 1,
                "precioUnitario": 110000,
                "ivaTipo": 4,
                "iva": 10,
                "ivaBase": 50,
                "baseGravada": 50000,
                "liquidacionIva": 5000,
            }
        ]
        item = self._build(invoice=data).DE.gDtipDE.gCamItem[0]
        # [100 * 110000 * 50] / [10000 + 500] = 52380.95...
        self.assertEqual(
            item.gCamIVA.dBasExe.quantize(Decimal("0.01")),
            (Decimal("550000000") / Decimal("10500")).quantize(Decimal("0.01")),
        )

    def test_build_serializes_to_xml(self):
        """El rDE serializa a XML bien formado con los datos esperados."""
        from xsdata.formats.dataclass.serializers import XmlSerializer

        xml = XmlSerializer().render(self._build())
        root = etree.fromstring(xml.encode())
        self.assertTrue(root.tag.endswith("rDE"))
        self.assertIn("80012345", xml)
        self.assertIn("PROD-001", xml)
        self.assertIn("Producto Test", xml)

    def test_rendered_xml_matches_the_schema(self):
        """Everything but the signature and the QR, which are added afterwards."""
        company = dict(
            self._get_sample_company_data(),
            actividadEconomicaCodigo="46900",
            departamentoDescripcion="CENTRAL",
            ciudadDescripcion="AREGUA",
        )
        invoice = dict(
            self._get_sample_invoice_data(),
            timbrado="12345678",
            timbradoFechaInicio="2025-01-01",
        )
        xml = self.env["l10n_py.edi.connector"]._sifen_serialize_rde(
            self._build(invoice=invoice, company=company)
        )
        self.assertNotIn('xmlns=""', xml)
        xsd = Path(pysifen.__file__).parent / "de/schemas/v150/siRecepDE_v150.xsd"
        schema = etree.XMLSchema(etree.parse(str(xsd)))
        self.assertFalse(schema.validate(etree.fromstring(xml.encode())))
        errors = [error.message for error in schema.error_log]
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("Expected is ( {http://www.w3.org/2000/09/xmldsig#}", errors[0])

    def test_build_codes_with_description(self):
        data = dict(self._get_sample_invoice_data(), tipoTransaccion=9)
        data["cliente"].update(
            departamento=15,
            departamentoDescripcion="PTE. HAYES",
            ciudad=1,
            ciudadDescripcion="BENJAMIN ACEVAL",
            pais="USA",
            paisDescripcion="United States",
        )
        data["moneda"] = "USD"
        general = self._build(invoice=data).DE.gDatGralOpe
        self.assertEqual(general.gOpeCom.dDesTipTra.value, "Anticipo")
        self.assertEqual(general.gDatRec.dDesDepRec, "PTE. HAYES")
        self.assertEqual(general.gDatRec.dDesCiuRec, "BENJAMIN ACEVAL")
        self.assertEqual(general.gDatRec.dDesPaisRe, "Estados Unidos de América")
        self.assertEqual(general.gOpeCom.dDesMoneOpe, "US Dollar")

    def test_build_receiver_identity(self):
        """RUC for taxpayers, document for the others, also foreign ones."""
        data = self._get_sample_invoice_data()
        customer = data["cliente"]
        customer.update(
            tipoContribuyente="2", documentoTipo=1, documentoNumero="1234567"
        )
        rec = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertEqual((rec.dRucRec, rec.iTiContRec), ("12345678", "2"))
        self.assertFalse(rec.iTipIDRec or rec.dNumIDRec)
        customer.update(naturalezaReceptor="2", tipoOperacion="2")
        rec = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertEqual((rec.iTipIDRec, rec.dNumIDRec), ("1", "1234567"))
        self.assertFalse(rec.dRucRec or rec.iTiContRec)
        customer.update(naturalezaReceptor="1", tipoOperacion="4", pais="USA")
        rec = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertEqual(rec.iNatRec, "2")
        self.assertEqual((rec.iTipIDRec, rec.dNumIDRec), ("1", "1234567"))
        self.assertFalse(rec.dRucRec or rec.iTiContRec)

    def test_build_receiver_address(self):
        """Number, department and city go with the address, or nothing goes."""
        data = self._get_sample_invoice_data()
        receiver = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertFalse(receiver.dDirRec or receiver.dNumCasRec)
        data["cliente"].update(departamento=1, ciudad=1)
        receiver = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertEqual(receiver.dDirRec, "Calle Test 123")
        self.assertEqual((receiver.dNumCasRec, receiver.cDepRec), (123, 1))
        # A foreign customer must have an address, without department nor city
        data["cliente"].update(tipoOperacion="4", pais="ARG", numeroCasa="")
        receiver = self._build(invoice=data).DE.gDatGralOpe.gDatRec
        self.assertEqual((receiver.dDirRec, receiver.dNumCasRec), ("Calle Test 123", 0))
        self.assertFalse(receiver.cDepRec or receiver.cCiuRec)

    def test_build_credit_note(self):
        """No payment condition (1501) and the CDC of the original document."""
        data = self._get_sample_invoice_data()
        data["tipoDocumento"] = 5
        data["documentosAsociados"] = [{"tipo": 1, "cdc": _CDC}]
        de = self._build(invoice=data).DE
        self.assertIsNone(de.gDtipDE.gCamCond)
        self.assertIsNone(de.gDatGralOpe.gOpeCom.iTipTra)
        self.assertEqual(de.gCamDEAsoc[0].dCdCDERef, _CDC)

    def test_build_term_or_instalments(self):
        """SIFEN rejects a term together with its instalments (1706, 1751)."""
        data = self._get_sample_invoice_data()
        credito = {
            "tipo": 1,
            "plazo": "30 días",
            "cuotas": 1,
            "infoCuotas": [
                {"moneda": "PYG", "monto": 200000, "vencimiento": "2025-02-14"}
            ],
        }
        data["condicion"] = {"tipo": 2, "credito": credito}
        cred = self._build(invoice=data).DE.gDtipDE.gCamCond.gPagCred
        self.assertEqual(cred.dPlazoCre, "30 días")
        self.assertFalse(cred.dCuotas or cred.gCuotas)

        credito.update(tipo=2, cuotas=2, infoCuotas=credito["infoCuotas"] * 2)
        cred = self._build(invoice=data).DE.gDtipDE.gCamCond.gPagCred
        self.assertFalse(cred.dPlazoCre)
        self.assertEqual((cred.dCuotas, len(cred.gCuotas)), (2, 2))

    def test_build_item_discount_and_unit(self):
        data = self._get_sample_invoice_data()
        data["items"][0].update(unidadMedida=83, descuento=10000)
        de = self._build(invoice=data).DE
        item = de.gDtipDE.gCamItem[0]
        self.assertEqual((item.cUniMed, item.dDesUniMed), (83, "kg"))
        value = item.gValorItem
        self.assertEqual(value.dTotBruOpeItem, 200000)
        self.assertEqual(value.gValorRestaItem.dDescItem, 10000)
        self.assertEqual(value.gValorRestaItem.dPorcDesIt, 10)
        self.assertEqual(value.gValorRestaItem.dTotOpeItem, 180000)
        self.assertEqual(de.gTotSub.dTotDesc, 20000)
        self.assertEqual(de.gTotSub.dDescTotal, 20000)

    def test_build_totals_by_currency(self):
        """The total in guaranies only goes in foreign currency documents."""
        data = self._get_sample_invoice_data()
        data["totales"]["totalPYG"] = 1460000000
        gtotsub = self._build(invoice=data).DE.gTotSub
        self.assertEqual(gtotsub.dTotGralOpe, 200000)
        self.assertIsNone(gtotsub.dTotalGs)

        data.update(moneda="USD", tipoCambio=7300)
        gtotsub = self._build(invoice=data).DE.gTotSub
        self.assertEqual(gtotsub.dTotGralOpe, 200000)
        self.assertEqual(gtotsub.dTotalGs, 1460000000)
