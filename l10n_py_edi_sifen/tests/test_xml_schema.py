# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import base64
import hashlib
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pysifen
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.l10n_py_account.tests.common import create_py_company

NS = {"s": "http://ekuatia.set.gov.py/sifen/xsd"}
XSD_PATH = Path(pysifen.__file__).parent / "de/schemas/v150/siRecepDE_v150.xsd"
APPROVED = b"<r><dEstRes>Aprobado</dEstRes><dProtAut>1</dProtAut></r>"


def is_signature_valid(root):
    """Without signxml: old versions accept their own wrong signatures."""

    def canonicalize(node, exclusive):
        copy = etree.Element(node.tag, node.attrib, nsmap=node.nsmap)
        copy.extend(deepcopy(node)[:])
        return etree.tostring(copy, method="c14n", exclusive=exclusive)

    digest = hashlib.sha256(canonicalize(root.find("{*}DE"), True)).digest()
    certificate = x509.load_der_x509_certificate(
        base64.b64decode(root.findtext(".//{*}X509Certificate"))
    )
    certificate.public_key().verify(
        base64.b64decode(root.findtext(".//{*}SignatureValue")),
        canonicalize(root.find(".//{*}SignedInfo"), False),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return digest == base64.b64decode(root.findtext(".//{*}DigestValue"))


@tagged("post_install", "-at_install", "l10n_py")
class TestXmlSchema(TransactionCase):
    """The signed XML of posted invoices is valid for SIFEN v150.

    Only the SOAP call is mocked: what is checked is the document that would be
    transmitted. The XSD does not check amounts, so the arithmetic rules of the
    technical manual are asserted apart.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = create_py_company(
            cls,
            l10n_py_ruc="80012345",
            l10n_py_economic_activity_code="46900",
            l10n_py_economic_activity="Comercio al por mayor",
            l10n_py_department_code="1",
            l10n_py_city_code="1",
            street="Avenida Mariscal López",
            city="Asunción",
            state_id=cls.env.ref("l10n_py_base.state_py_asuncion").id,
            phone="021123456",
            email="emisor@example.com",
            l10n_py_certificate=cls._create_certificate(),
            l10n_py_certificate_password="test",
        )
        cls.connector = cls.env["l10n_py.edi.connector"].create(
            {
                "name": "SIFEN",
                "company_id": cls.company.id,
                "provider_type": "sifen",
                "environment": "test",
                "l10n_py_csc": "ABCD0000000000000000000000000000",
            }
        )
        state = cls.env.ref("l10n_py_base.state_py_canindeyu")
        city = cls.env["res.city"].search(
            [("state_id", "=", state.id), ("l10n_py_code", "!=", False)], limit=1
        )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Cliente Paraguay SA",
                "is_company": True,
                "country_id": cls.env.ref("base.py").id,
                "l10n_py_taxpayer_type": "1",
                "l10n_py_ruc": "80009401",
                "street": "Calle Palma",
                "state_id": state.id,
                "city_id": city.id,
                "city": city.name,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Harina",
                "default_code": "HAR",
                "l10n_py_ncm_code": "11010010",
                "l10n_py_unit_code": 83,
            }
        )
        cls.tax_10, cls.tax_5, cls.tax_exempt = (
            cls.env["account.chart.template"].ref(xmlid)
            for xmlid in (
                "py_tax_vat_10_ventas",
                "py_tax_vat_5_ventas",
                "py_tax_vat_exento_ventas",
            )
        )
        cls.journals = {
            code: cls._create_journal(code, name)
            for code, name in (("1", "F"), ("5", "N"))
        }
        cls.schema = etree.XMLSchema(etree.parse(str(XSD_PATH)))

    @classmethod
    def _create_certificate(cls):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SIFEN test")])
        now = datetime.now()
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=2))
            .not_valid_after(now + timedelta(days=2))
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=True,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .sign(key, hashes.SHA256())
        )
        return base64.b64encode(
            pkcs12.serialize_key_and_certificates(
                b"test", key, cert, None, serialization.BestAvailableEncryption(b"test")
            )
        )

    @classmethod
    def _create_journal(cls, doc_code, name):
        today = fields.Date.today()
        authorization = cls.env["account.authorization"].create(
            {
                "name": f"1234567{doc_code}",
                "date_from": today - timedelta(days=30),
                "date_to": today + timedelta(days=335),
                "invoice_number_from": 1,
                "invoice_number_to": 1000,
                "establishment": "001",
                "expedition_point": "001",
                "l10n_latam_document_type_id": cls._document_type(doc_code).id,
                "company_id": cls.company.id,
            }
        )
        return cls.env["account.journal"].create(
            {
                "name": name,
                "type": "sale",
                "code": f"XS{doc_code}",
                "company_id": cls.company.id,
                "l10n_latam_use_documents": True,
                "l10n_py_establishment": "001",
                "l10n_py_point": "001",
                "l10n_py_authorization_id": authorization.id,
            }
        )

    @classmethod
    def _document_type(cls, code):
        return cls.env["l10n_latam.document.type"].search(
            [("country_id.code", "=", "PY"), ("code", "=", code)], limit=1
        )

    def _create_invoice(self, lines, doc_code="1", post=True, **vals):
        """``lines``: tuples of (quantity, price_unit, discount, tax)."""
        journal = self.journals[doc_code]
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_refund" if doc_code == "5" else "out_invoice",
                "partner_id": self.partner.id,
                "journal_id": journal.id,
                "invoice_date": fields.Date.today(),
                "l10n_py_authorization_id": journal.l10n_py_authorization_id.id,
                "l10n_latam_document_type_id": self._document_type(doc_code).id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "quantity": quantity,
                            "price_unit": price_unit,
                            "discount": discount,
                            "tax_ids": [Command.set(tax.ids)],
                        }
                    )
                    for quantity, price_unit, discount, tax in lines
                ],
                **vals,
            }
        )
        if post:
            invoice.action_post()
        return invoice

    def _send(self, invoice):
        """Send the invoice and return the DE of the XML that was transmitted."""
        with patch.object(
            type(self.connector), "_sifen_recibe", return_value=APPROVED
        ) as recibe:
            invoice.action_send_edi()
        recibe.assert_called_once()
        self.assertEqual(invoice.l10n_py_edi_status, "accepted")
        root = etree.fromstring(recibe.call_args.args[0].encode())
        self.schema.assertValid(root)
        # SIFEN rejects any namespace prefix (0106)
        self.assertEqual({el.prefix for el in root.iter(etree.Element)}, {None})
        self.assertTrue(is_signature_valid(root))
        self.assertEqual(
            [el.get("Algorithm") for el in root.iter("{*}Transform")],
            [
                "http://www.w3.org/2000/09/xmldsig#enveloped-signature",
                "http://www.w3.org/2001/10/xml-exc-c14n#",
            ],
        )
        self.assertEqual(self._text(root, "//s:DE/@Id"), invoice.l10n_py_cdc)
        self._check_amounts(root)
        return root

    def _text(self, node, path):
        found = node.xpath(path, namespaces=NS)
        return (getattr(found[0], "text", None) or str(found[0])) if found else None

    def _amount(self, node, tag):
        return Decimal(self._text(node, f".//s:{tag}") or 0)

    def _check_amounts(self, root):
        """Arithmetic validations; SIFEN tolerates a difference of 0.5."""
        items = root.findall(".//s:gCamItem", NS)

        def total(tag, rate=None):
            return sum(
                self._amount(item, tag)
                for item in items
                if rate is None or self._amount(item, "dTasaIVA") == rate
            )

        def check(value, expected):
            self.assertAlmostEqual(value, expected, delta=Decimal("0.5"))

        for item in items:
            price = self._amount(item, "dPUniProSer")
            discount = self._amount(item, "dDescItem")
            quantity = self._amount(item, "dCantProSer")
            net = self._amount(item, "dTotOpeItem")
            tolerance = Decimal("0.0001")
            self.assertAlmostEqual(
                self._amount(item, "dTotBruOpeItem"), price * quantity, delta=tolerance
            )
            self.assertAlmostEqual(net, (price - discount) * quantity, delta=tolerance)
            if discount:
                self.assertAlmostEqual(
                    self._amount(item, "dPorcDesIt"),
                    discount * 100 / price,
                    delta=Decimal("0.8"),
                )
        check(self._amount(root, "dTotOpe"), total("dTotOpeItem"))
        self.assertEqual(
            self._amount(root, "dTotGralOpe"), self._amount(root, "dTotOpe")
        )
        for rate in (5, 10):
            check(self._amount(root, f"dSub{rate}"), total("dTotOpeItem", rate))
            check(self._amount(root, f"dIVA{rate}"), total("dLiqIVAItem", rate))
            check(self._amount(root, f"dBaseGrav{rate}"), total("dBasGravIVA", rate))
        for tag, parts in (("dTotIVA", "dIVA"), ("dTBasGraIVA", "dBaseGrav")):
            self.assertEqual(
                self._amount(root, tag),
                self._amount(root, f"{parts}5") + self._amount(root, f"{parts}10"),
            )

    def test_cash_invoice_with_all_vat_rates(self):
        """The totals of the VAT add up the items, without rounding each rate."""
        invoice = self._create_invoice(
            [
                (1, 914, 0, self.tax_10),
                (1, 969, 0, self.tax_5),
                (2, 10000, 0, self.tax_exempt),
            ],
            invoice_payment_term_id=self.env.ref(
                "account.account_payment_term_immediate"
            ).id,
        )
        root = self._send(invoice)
        self.assertEqual(self._text(root, "//s:iCondOpe"), "1")
        kude, _type = self.env["ir.actions.report"]._render_qweb_html(
            "l10n_py_edi_base.kude_report_template", invoice.ids
        )
        self.assertRegex(kude.decode(), r"Cond\. Venta: </strong>\s*Contado")
        self.assertEqual(self._text(root, "//s:cUniMed"), "83")
        self.assertEqual(self._text(root, "//s:dDesUniMed"), "kg")
        self.assertEqual(self._text(root, "//s:cActEco"), "46900")
        # SIFEN rejects a code without its description
        self.assertEqual(self._text(root, "//s:dDesTipTra"), "Venta de mercadería")
        self.assertEqual(self._text(root, "//s:cDepRec"), "18")
        self.assertEqual(self._text(root, "//s:dDesDepRec"), "CANINDEYU")
        self.assertEqual(self._text(root, "//s:dNumCasRec"), "0")
        self.assertEqual(self._amount(root, "dTotIVA"), Decimal("139.79"))
        self.assertEqual(self._amount(root, "dTBasGraIVA"), Decimal("1882.21"))
        # F023 must not exist in guaranies
        self.assertIsNone(self._text(root, "//s:dTotalGs"))

    def test_credit_invoices(self):
        root = self._send(
            self._create_invoice(
                [(1, 100000, 0, self.tax_10)],
                invoice_payment_term_id=self.env.ref(
                    "account.account_payment_term_30days"
                ).id,
            )
        )
        self.assertEqual(self._text(root, "//s:iCondOpe"), "2")
        self.assertEqual(self._text(root, "//s:iCondCred"), "1")
        self.assertEqual(self._text(root, "//s:dPlazoCre"), "30 días")
        # SIFEN rejects the instalments of a plain term (1706, 1751)
        self.assertFalse(root.xpath("//s:dCuotas|//s:gCuotas", namespaces=NS))

        term = self.env["account.payment.term"].create(
            {
                "name": "30/60",
                "line_ids": [
                    Command.create(
                        {"value": "percent", "value_amount": 50, "nb_days": days}
                    )
                    for days in (30, 60)
                ],
            }
        )
        invoice = self._create_invoice(
            [(1, 100001, 0, self.tax_10)], invoice_payment_term_id=term.id
        )
        root = self._send(invoice)
        self.assertEqual(self._text(root, "//s:iCondCred"), "2")
        self.assertEqual(self._text(root, "//s:dCuotas"), "2")
        self.assertIsNone(self._text(root, "//s:dPlazoCre"))
        self.assertEqual(
            sum(Decimal(e.text) for e in root.findall(".//s:dMonCuota", NS)),
            Decimal(str(invoice.amount_total)),
        )

    def test_discount(self):
        root = self._send(
            self._create_invoice(
                [
                    (3, 10000, 10, self.tax_10),
                    (2, 5000, 100, self.tax_10),
                    (1, 1500, 99.9, self.tax_exempt),
                ]
            )
        )
        items = root.findall(".//s:gCamItem", NS)
        # The declared price doesn't carry the rounding of the discounted total
        for item, price in zip(items, (11000, 5500, 1500), strict=True):
            self.assertEqual(self._amount(item, "dPUniProSer"), price)
        self.assertEqual(self._amount(items[1], "dDescItem"), 5500)
        discount = sum(
            self._amount(item, "dDescItem") * self._amount(item, "dCantProSer")
            for item in items
        )
        self.assertAlmostEqual(self._amount(root, "dTotDesc"), discount, 6)
        self.assertAlmostEqual(self._amount(root, "dDescTotal"), discount, 6)

    def test_line_in_another_unit(self):
        """A dozen is declared as 12 of the unit of the product."""
        invoice = self._create_invoice([(1, 1, 0, self.tax_10)], post=False)
        invoice.invoice_line_ids.write(
            {
                "product_uom_id": self.env.ref("uom.product_uom_dozen").id,
                "quantity": 2,
                "price_unit": 12000,
            }
        )
        invoice.action_post()
        root = self._send(invoice)
        self.assertEqual(self._amount(root, "dCantProSer"), 24)
        self.assertEqual(self._amount(root, "dPUniProSer"), 1100)

    def test_foreign_currency(self):
        usd = self.env.ref("base.USD")
        usd.active = True
        lines = [(3, 33.33, 5, self.tax_10), (1, 10.01, 0, self.tax_5)]
        invoice = self._create_invoice(lines, currency_id=usd.id)
        with self.assertRaisesRegex(UserError, "tipo de cambio"):
            invoice.action_send_edi()
        invoice.l10n_py_exchange_rate = 7300.5
        root = self._send(invoice)
        self.assertEqual(
            self._amount(root, "dTotGralOpe"), Decimal(str(invoice.amount_total))
        )
        self.assertAlmostEqual(
            self._amount(root, "dTotalGs"),
            Decimal(str(invoice.amount_total)) * Decimal("7300.5"),
            delta=Decimal("0.5"),
        )

    def test_credit_note(self):
        invoice = self._create_invoice([(1, 100000, 0, self.tax_10)])
        self._send(invoice)
        refund = self._create_invoice(
            [(1, 100000, 0, self.tax_10)],
            doc_code="5",
            l10n_py_associated_document_ids=[
                Command.create({"association_type": "1", "cdc": invoice.l10n_py_cdc})
            ],
        )
        root = self._send(refund)
        self.assertEqual(self._text(root, "//s:iTiDE"), "5")
        self.assertEqual(self._text(root, "//s:dCdCDERef"), invoice.l10n_py_cdc)
        # SIFEN rejects the payment condition in a credit note (1501)
        self.assertIsNone(self._text(root, "//s:gCamCond"))

    def test_send_requirements(self):
        invoice = self._create_invoice([(1, 1000, 0, self.tax_10)], post=False)
        with self.assertRaises(UserError):
            invoice.action_send_edi()
        invoice.action_post()
        self.company.l10n_py_economic_activity_code = False
        self.product.l10n_py_unit_code = 4242
        with self.assertRaisesRegex(UserError, "(?s)actividad económica.*4242"):
            invoice.action_send_edi()
