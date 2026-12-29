# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import re

from odoo import models

from ..services.units import DEFAULT_UNIT_CODE, UNIT_DESCRIPTIONS


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_py_uses_sifen(self):
        self.ensure_one()
        connector = (
            self.env["l10n_py.edi.connector"]
            .sudo()
            .search([("company_id", "=", self.company_id.id)], limit=1)
        )
        return connector.provider_type == "sifen"

    def _prepare_invoice_lines(self):
        items = super()._prepare_invoice_lines()
        if self._l10n_py_uses_sifen():
            lines = self.invoice_line_ids.filtered(
                lambda line: line.display_type not in ("line_section", "line_note")
            )
            for item, line in zip(items, lines, strict=True):
                item.update(self._l10n_py_sifen_item_data(line))
        return items

    def _l10n_py_sifen_item_data(self, line):
        """Quantity and tax-included amounts, in the unit of the product.

        The unit price and discount keep 8 decimals (tMontoBase): rounding them to
        the currency breaks (E721 - EA002) * E711 = EA008.
        """
        product = line.product_id
        quantity = line.quantity
        if product and line.product_uom_id:
            quantity = round(
                line.product_uom_id._compute_quantity(
                    quantity, product.uom_id, round=False
                ),
                8,
            )
        data = {
            "unidadMedida": product.l10n_py_unit_code or DEFAULT_UNIT_CODE,
            "cantidad": quantity,
            "totalItem": line.price_total,
        }
        if quantity:
            gross_total = line.price_total
            if line.discount > 0:
                gross_total = line.tax_ids.compute_all(
                    line.price_unit,
                    currency=line.currency_id,
                    quantity=line.quantity,
                    product=product,
                    partner=self.partner_id,
                )["total_included"]
            data["precioUnitario"] = round(gross_total / quantity, 8)
            data["descuento"] = round((gross_total - line.price_total) / quantity, 8)
        return data

    def _validate_edi_document_type(self):
        errors = super()._validate_edi_document_type()
        if self._l10n_py_uses_sifen():
            errors.extend(self._l10n_py_sifen_validate())
        return errors

    def _l10n_py_sifen_validate(self):
        errors = []
        company = self.company_id
        activity_code = (company.l10n_py_economic_activity_code or "").strip()
        if not re.fullmatch(r"[0-9A-Z]{1,8}", activity_code):
            errors.append(
                self.env._(
                    "Configure el código de actividad económica de la empresa: "
                    "hasta 8 números o letras mayúsculas."
                )
            )
        if not (company.l10n_py_economic_activity or "").strip():
            errors.append(
                self.env._(
                    "Configure la descripción de la actividad económica de la empresa."
                )
            )
        # Export invoices already have this check
        if (
            self.currency_id.name != "PYG"
            and (self.l10n_py_exchange_rate or 0) <= 0
            and not self._l10n_py_is_export()
        ):
            errors.append(
                self.env._(
                    "La factura en moneda extranjera requiere un tipo de cambio "
                    "mayor a cero para informar el total en guaraníes."
                )
            )
        for product in self.invoice_line_ids.product_id:
            code = product.l10n_py_unit_code or DEFAULT_UNIT_CODE
            if code not in UNIT_DESCRIPTIONS:
                errors.append(
                    self.env._(
                        "El producto %(product)s tiene un código de unidad de "
                        "medida (%(code)s) que no existe en el catálogo de SIFEN.",
                        product=product.name,
                        code=code,
                    )
                )
        return errors
