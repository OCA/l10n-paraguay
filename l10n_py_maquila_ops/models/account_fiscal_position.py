# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command, models


class AccountFiscalPosition(models.Model):
    _inherit = "account.fiscal.position"

    def _l10n_py_ensure_iva_zero_maps(self, tax_use):
        """Map every positive-rate percent tax of ``tax_use`` to 0%.

        Odoo 19 stores tax mapping on ``account.tax``: the replacement
        tax is linked on the fiscal position (``tax_ids``) and lists
        the domestic taxes it replaces in ``original_tax_ids``.
        """
        py = self.env.ref("base.py", raise_if_not_found=False)
        for fp in self:
            company = fp.company_id or self.env.company
            Tax = self.env["account.tax"].with_company(company)
            domain = [
                ("company_id", "=", company.id),
                ("type_tax_use", "=", tax_use),
                ("amount_type", "=", "percent"),
            ]
            sources = Tax.search(domain + [("amount", ">", 0)])
            if not sources:
                continue
            affectation = "2" if tax_use == "sale" else "3"
            dest = fp.tax_ids.filtered(
                lambda tax: tax.amount == 0 and tax.type_tax_use == tax_use
            )[:1]
            if not dest:
                dest = Tax.search(
                    domain
                    + [
                        ("amount", "=", 0),
                        ("l10n_py_iva_affectation", "=", affectation),
                    ],
                    limit=1,
                ) or Tax.search(domain + [("amount", "=", 0)], limit=1)
            if not dest:
                group = self.env["account.tax.group"].search(
                    [("country_id", "=", py.id if py else False)],
                    limit=1,
                )
                if not group:
                    group = self.env["account.tax.group"].create(
                        {
                            "name": "IVA Maquila",
                            "country_id": py.id if py else False,
                        }
                    )
                dest = Tax.create(
                    {
                        "name": "IVA 0% Maquila",
                        "amount": 0,
                        "amount_type": "percent",
                        "type_tax_use": tax_use,
                        "tax_group_id": group.id,
                        "company_id": company.id,
                        "country_id": py.id if py else False,
                        "l10n_py_iva_affectation": affectation,
                    }
                )
            dest.original_tax_ids = [Command.link(tax_id) for tax_id in sources.ids]
            fp.tax_ids = [Command.link(dest.id)]
