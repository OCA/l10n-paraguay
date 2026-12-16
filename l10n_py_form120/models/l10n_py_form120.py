# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import calendar
from datetime import date

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare

SALE_MOVE_TYPES = ("out_invoice", "out_refund")
PURCHASE_MOVE_TYPES = ("in_invoice", "in_refund")

MONTH_SELECTION = [
    ("1", "January"),
    ("2", "February"),
    ("3", "March"),
    ("4", "April"),
    ("5", "May"),
    ("6", "June"),
    ("7", "July"),
    ("8", "August"),
    ("9", "September"),
    ("10", "October"),
    ("11", "November"),
    ("12", "December"),
]


def _form120_bucket(tax):
    """Classify a tax for the figures this module can derive from invoices.

    Exonerado is checked before the zero rate, because a 0 % exonerado tax
    must not be reported as exento. Gravado parcial follows its nominal rate.
    """
    if tax.l10n_py_iva_affectation == "2":
        return "exonerado"
    if tax.l10n_py_iva_affectation == "3" or _rate_is(tax, 0):
        return "exento"
    if _rate_is(tax, 10):
        return "10"
    if _rate_is(tax, 5):
        return "5"
    return None


def _rate_is(tax, rate):
    return float_compare(tax.amount, rate, precision_digits=2) == 0


class L10nPyForm120(models.Model):
    """Monthly IVA figures for Formulario 120, taken from posted tax lines.

    Sales contribute the 10 % and 5 % bases and tax, plus the exempt and
    exonerated bases. Purchases contribute the gross 10 % and 5 % credit.
    Customer and vendor credit notes subtract. Posted IVA withholding
    certificates add credit. A balance in favor carries to the next month.
    The proportional credit, the six-month export accumulation and the
    late-filing fine are not computed.
    """

    _name = "l10n_py.form120"
    _description = "Form 120 (VAT)"
    _rec_name = "name"
    _order = "year desc, month desc, id desc"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    year = fields.Integer(
        required=True,
        default=lambda self: fields.Date.context_today(self).year,
    )
    month = fields.Selection(
        MONTH_SELECTION,
        required=True,
        default=lambda self: str(fields.Date.context_today(self).month),
    )
    name = fields.Char(string="Period", compute="_compute_name")
    date_from = fields.Date(string="Start date", compute="_compute_period", store=True)
    date_to = fields.Date(string="End date", compute="_compute_period", store=True)

    sale_base_10 = fields.Monetary(string="Taxed base 10%", readonly=True)
    sale_tax_10 = fields.Monetary(string="VAT debit 10%", readonly=True)
    sale_base_5 = fields.Monetary(string="Taxed base 5%", readonly=True)
    sale_tax_5 = fields.Monetary(string="VAT debit 5%", readonly=True)
    sale_base_exento = fields.Monetary(string="Exempt base", readonly=True)
    sale_base_exonerado = fields.Monetary(string="Exonerated base", readonly=True)
    sale_base_export = fields.Monetary(string="Export base", readonly=True)
    purchase_base_10 = fields.Monetary(string="Purchase base 10%", readonly=True)
    purchase_tax_10 = fields.Monetary(string="Input VAT 10%", readonly=True)
    purchase_base_5 = fields.Monetary(string="Purchase base 5%", readonly=True)
    purchase_tax_5 = fields.Monetary(string="Input VAT 5%", readonly=True)
    purchase_base_import_10 = fields.Monetary(string="Import base 10%", readonly=True)
    purchase_tax_import_10 = fields.Monetary(string="Import VAT 10%", readonly=True)
    purchase_base_import_5 = fields.Monetary(string="Import base 5%", readonly=True)
    purchase_tax_import_5 = fields.Monetary(string="Import VAT 5%", readonly=True)
    withholding_amount = fields.Monetary(string="Withholdings", readonly=True)
    opening_balance = fields.Monetary(
        string="Opening balance",
        help="Used only when the previous month has no Form 120.",
    )
    previous_balance = fields.Monetary(
        string="Previous balance in favor", readonly=True
    )
    tax_to_pay = fields.Monetary(string="VAT to pay", readonly=True)
    balance_in_favor = fields.Monetary(string="Balance in favor", readonly=True)
    has_previous = fields.Boolean(compute="_compute_has_previous")
    withholding_count = fields.Integer(compute="_compute_withholding_count")
    payment_count = fields.Integer(compute="_compute_payment_count")

    _period_unique = models.Constraint(
        "unique(company_id, year, month)",
        "A Form 120 already exists for this company and period.",
    )

    @api.depends("year", "month", "company_id")
    def _compute_has_previous(self):
        for rec in self:
            rec.has_previous = bool(rec._previous_form())

    @api.depends("date_from", "date_to", "company_id")
    def _compute_withholding_count(self):
        withholding = self.env["l10n_py.iva.withholding"]
        for rec in self:
            domain = rec._withholding_domain(posted_only=False)
            rec.withholding_count = withholding.search_count(domain) if domain else 0

    @api.depends("company_id")
    def _compute_payment_count(self):
        payment = self.env["l10n_py.iva.payment"]
        for rec in self:
            rec.payment_count = (
                payment.search_count([("form120_id", "=", rec.id)]) if rec.id else 0
            )

    @api.depends("year", "month")
    def _compute_name(self):
        labels = dict(self._fields["month"]._description_selection(self.env))
        for rec in self:
            label = labels.get(rec.month)
            rec.name = f"{label} {rec.year}" if rec.year and label else False

    @api.depends("year", "month")
    def _compute_period(self):
        for rec in self:
            if rec.year and rec.month:
                month = int(rec.month)
                last_day = calendar.monthrange(rec.year, month)[1]
                rec.date_from = date(rec.year, month, 1)
                rec.date_to = date(rec.year, month, last_day)
            else:
                rec.date_from = False
                rec.date_to = False

    @api.constrains("year")
    def _check_year(self):
        for rec in self:
            if rec.year < 2000 or rec.year > 2100:
                raise ValidationError(self.env._("The period year is not valid."))

    @api.model_create_multi
    def create(self, vals_list):
        try:
            with self.env.cr.savepoint():
                records = super().create(vals_list)
        except IntegrityError as err:
            if "l10n_py_form120_period_unique" not in str(err):
                raise
            raise ValidationError(
                self.env._("A Form 120 already exists for this company and period.")
            ) from err
        records.action_compute()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {"year", "month", "company_id", "opening_balance"} & set(vals):
            self.action_compute()
        return res

    def action_compute(self):
        """Recompute this period and every later one that already exists.

        A later month reads the stored balance in favor, so it has to be
        refreshed after this month changes.
        """
        pending = self
        seen = set()
        while pending:
            rec = pending[0]
            pending = pending[1:]
            if rec.id in seen:
                continue
            seen.add(rec.id)
            super(L10nPyForm120, rec).write(rec._settle(rec._prepare_amounts()))
            nxt = rec._next_form()
            if nxt:
                pending |= nxt
        return True

    def _prepare_amounts(self):
        self.ensure_one()
        sale = self._sum_buckets("sale", SALE_MOVE_TYPES)
        purchase = self._sum_buckets("purchase", PURCHASE_MOVE_TYPES)
        currency = self.company_id.currency_id

        def rnd(amount):
            return currency.round(amount)

        return {
            "sale_base_10": rnd(sale["10"]["base"]),
            "sale_tax_10": rnd(sale["10"]["tax"]),
            "sale_base_5": rnd(sale["5"]["base"]),
            "sale_tax_5": rnd(sale["5"]["tax"]),
            "sale_base_exento": rnd(sale["exento"]["base"]),
            "sale_base_exonerado": rnd(sale["exonerado"]["base"]),
            "sale_base_export": rnd(sale["export"]["base"]),
            "purchase_base_10": rnd(purchase["10"]["base"]),
            "purchase_tax_10": rnd(purchase["10"]["tax"]),
            "purchase_base_5": rnd(purchase["5"]["base"]),
            "purchase_tax_5": rnd(purchase["5"]["tax"]),
            "purchase_base_import_10": rnd(purchase["import_10"]["base"]),
            "purchase_tax_import_10": rnd(purchase["import_10"]["tax"]),
            "purchase_base_import_5": rnd(purchase["import_5"]["base"]),
            "purchase_tax_import_5": rnd(purchase["import_5"]["tax"]),
            "withholding_amount": rnd(self._withholding_amount()),
            "previous_balance": rnd(self._previous_balance()),
            "tax_to_pay": 0.0,
            "balance_in_favor": 0.0,
        }

    def _settle(self, amounts):
        currency = self.company_id.currency_id
        debit = amounts["sale_tax_10"] + amounts["sale_tax_5"]
        credit = (
            amounts["purchase_tax_10"]
            + amounts["purchase_tax_5"]
            + amounts["purchase_tax_import_10"]
            + amounts["purchase_tax_import_5"]
            + amounts["withholding_amount"]
            + amounts["previous_balance"]
        )
        net = currency.round(debit - credit)
        if currency.compare_amounts(net, 0) >= 0:
            amounts["tax_to_pay"] = net
            amounts["balance_in_favor"] = 0.0
        else:
            amounts["tax_to_pay"] = 0.0
            amounts["balance_in_favor"] = currency.round(-net)
        return amounts

    def action_view_withholdings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("IVA withholdings"),
            "res_model": "l10n_py.iva.withholding",
            "view_mode": "list,form",
            "domain": self._withholding_domain(posted_only=False),
            "context": {"default_company_id": self.company_id.id},
        }

    def action_view_payments(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Payment guides"),
            "res_model": "l10n_py.iva.payment",
            "view_mode": "list,form",
            "domain": [("form120_id", "=", self.id)],
            "context": {
                "default_company_id": self.company_id.id,
                "default_form120_id": self.id,
                "default_amount": self.tax_to_pay,
            },
        }

    def _previous_period(self):
        self.ensure_one()
        month = int(self.month)
        if month == 1:
            return self.year - 1, "12"
        return self.year, str(month - 1)

    def _next_form(self):
        self.ensure_one()
        if not self.year or not self.month:
            return self.browse()
        month = int(self.month)
        if month == 12:
            year, next_month = self.year + 1, "1"
        else:
            year, next_month = self.year, str(month + 1)
        return self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("year", "=", year),
                ("month", "=", next_month),
            ],
            limit=1,
        )

    def _previous_form(self):
        self.ensure_one()
        if not self.year or not self.month:
            return self.browse()
        year, month = self._previous_period()
        return self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("year", "=", year),
                ("month", "=", month),
            ],
            limit=1,
        )

    def _previous_balance(self):
        self.ensure_one()
        previous = self._previous_form()
        if previous:
            return previous.balance_in_favor
        return self.opening_balance or 0.0

    def _withholding_domain(self, posted_only=True):
        self.ensure_one()
        if not self.date_from:
            return []
        domain = [
            ("company_id", "=", self.company_id.id),
            ("date", ">=", self.date_from),
            ("date", "<=", self.date_to),
        ]
        if posted_only:
            domain.append(("state", "=", "posted"))
        return domain

    def _withholding_amount(self):
        self.ensure_one()
        domain = self._withholding_domain()
        if not domain:
            return 0.0
        certificates = self.env["l10n_py.iva.withholding"].search(domain)
        return sum(certificates.mapped("amount"))

    def _sum_buckets(self, type_tax_use, move_types):
        totals = {
            "10": {"base": 0.0, "tax": 0.0},
            "5": {"base": 0.0, "tax": 0.0},
            "exento": {"base": 0.0, "tax": 0.0},
            "exonerado": {"base": 0.0, "tax": 0.0},
            "export": {"base": 0.0, "tax": 0.0},
            "import_10": {"base": 0.0, "tax": 0.0},
            "import_5": {"base": 0.0, "tax": 0.0},
        }
        taxes = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type_tax_use", "=", type_tax_use),
            ]
        )
        buckets = {}
        for tax in taxes:
            bucket = _form120_bucket(tax)
            if bucket:
                buckets[tax.id] = bucket
        if not buckets or not self.date_from:
            return totals
        # A customer invoice credits the tax, so its balance is negative.
        # A vendor bill debits the tax. Credit notes flip the sign.
        sign = -1 if type_tax_use == "sale" else 1
        tax_domain = [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("tax_line_id", "in", list(buckets)),
            ("move_id.move_type", "in", list(move_types)),
            ("move_id.invoice_date", ">=", self.date_from),
            ("move_id.invoice_date", "<=", self.date_to),
        ]
        # A foreign vendor bill is an import. Its 5 % and 10 % credit is
        # reported apart from local purchases, and still counts as credit.
        splits = [(tax_domain, False)]
        if type_tax_use == "purchase":
            foreign = [
                ("move_id.partner_id.country_id", "!=", False),
                ("move_id.partner_id.country_id.code", "!=", "PY"),
            ]
            local = [
                "|",
                ("move_id.partner_id.country_id", "=", False),
                ("move_id.partner_id.country_id.code", "=", "PY"),
            ]
            splits = [(tax_domain + local, False), (tax_domain + foreign, True)]
        for domain, is_import in splits:
            rows = self.env["account.move.line"]._read_group(
                domain,
                ["tax_line_id"],
                ["tax_base_amount:sum", "balance:sum"],
            )
            for tax, base_sum, balance_sum in rows:
                bucket = buckets.get(tax.id) if tax else None
                if not bucket or bucket in ("exento", "exonerado"):
                    continue
                if is_import and bucket in ("10", "5"):
                    bucket = f"import_{bucket}"
                totals[bucket]["base"] += sign * (base_sum or 0.0)
                totals[bucket]["tax"] += sign * (balance_sum or 0.0)
        # A zero-rate tax does not produce a tax line, so the base is the
        # invoice line itself. A line that also carries a 5 % or 10 % tax
        # keeps that base on the rated tax line.
        zero_ids = [
            tax_id
            for tax_id, bucket in buckets.items()
            if bucket in ("exento", "exonerado")
        ]
        if not zero_ids:
            return totals
        lines = self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("tax_line_id", "=", False),
                ("tax_ids", "in", zero_ids),
                ("move_id.move_type", "in", list(move_types)),
                ("move_id.invoice_date", ">=", self.date_from),
                ("move_id.invoice_date", "<=", self.date_to),
            ]
        )
        for line in lines:
            rated = line.tax_ids.filtered(
                lambda tax: buckets.get(tax.id) in ("10", "5")
            )
            zero_taxes = line.tax_ids.filtered(
                lambda tax: buckets.get(tax.id) in ("exento", "exonerado")
            )
            if rated or not zero_taxes:
                continue
            bucket = buckets[zero_taxes[0].id]
            # Export sales use the zero-rate tax of the fiscal position.
            # The base belongs on its own line, not on the exempt base.
            if type_tax_use == "sale" and self._is_export(line.move_id):
                bucket = "export"
            totals[bucket]["base"] += sign * line.balance
        return totals

    def _is_export(self, move):
        """An export is the export fiscal position, or a partner abroad.

        A partner without a country stays a domestic sale.
        """
        position = move.fiscal_position_id
        if position and position.l10n_py_is_export:
            return True
        country = move.partner_id.country_id
        return bool(country) and country.code != "PY"
