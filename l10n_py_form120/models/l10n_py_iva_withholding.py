# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

WITHHOLDING_ACCOUNT_CODE = "1.01.03.05.02"


class L10nPyIvaWithholding(models.Model):
    """IVA withheld by a customer and certified to the seller.

    Posting debits the withholdings account and credits the customer, so the
    certificate can be reconciled with the invoice. Form 120 reads the posted
    certificates of the month.
    """

    _name = "l10n_py.iva.withholding"
    _description = "IVA withholding certificate"
    _order = "date desc, id desc"
    _rec_name = "number"

    number = fields.Char(string="Certificate number", required=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Withholding agent",
        required=True,
    )
    date = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    amount = fields.Monetary(required=True)
    invoice_id = fields.Many2one(
        "account.move",
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),"
        " ('partner_id', '=', partner_id), ('company_id', '=', company_id)]",
    )
    move_id = fields.Many2one("account.move", string="Journal entry", readonly=True)
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted")],
        default="draft",
        required=True,
        readonly=True,
    )

    _number_unique = models.Constraint(
        "unique(company_id, number)",
        "A withholding certificate with this number already exists.",
    )

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.currency_id.compare_amounts(rec.amount, 0) <= 0:
                raise ValidationError(
                    self.env._("The withheld amount must be positive.")
                )

    @api.constrains("invoice_id", "partner_id", "company_id")
    def _check_invoice(self):
        for rec in self:
            invoice = rec.invoice_id
            if not invoice:
                continue
            if (
                invoice.partner_id != rec.partner_id
                or invoice.company_id != rec.company_id
                or invoice.move_type != "out_invoice"
            ):
                raise ValidationError(
                    self.env._("The invoice does not belong to this withholding agent.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        try:
            with self.env.cr.savepoint():
                return super().create(vals_list)
        except IntegrityError as err:
            if "l10n_py_iva_withholding_number_unique" not in str(err):
                raise
            raise ValidationError(
                self.env._("A withholding certificate with this number already exists.")
            ) from err

    def write(self, vals):
        if not self.env.context.get("l10n_py_withholding_force") and any(
            rec.state == "posted" for rec in self
        ):
            raise UserError(
                self.env._("A posted withholding certificate cannot be changed.")
            )
        try:
            with self.env.cr.savepoint():
                return super().write(vals)
        except IntegrityError as err:
            if "l10n_py_iva_withholding_number_unique" not in str(err):
                raise
            raise ValidationError(
                self.env._("A withholding certificate with this number already exists.")
            ) from err

    def action_post(self):
        for rec in self:
            if rec.state == "posted":
                continue
            move = rec._create_move()
            move.action_post()
            rec._reconcile_invoice(move)
            rec.with_context(l10n_py_withholding_force=True).write(
                {"move_id": move.id, "state": "posted"}
            )
        return True

    def action_draft(self):
        for rec in self:
            move = rec.move_id
            if move:
                move.line_ids.remove_move_reconcile()
                if move.state == "posted":
                    move.button_draft()
                move.unlink()
            rec.with_context(l10n_py_withholding_force=True).write(
                {"move_id": False, "state": "draft"}
            )
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        if any(rec.state == "posted" for rec in self):
            raise UserError(
                self.env._("A posted withholding certificate cannot be changed.")
            )

    def _withholding_account(self):
        account = self.env["account.account"].search(
            [
                ("company_ids", "in", self.company_id.id),
                ("code", "=", WITHHOLDING_ACCOUNT_CODE),
            ],
            limit=1,
        )
        if not account:
            raise UserError(
                self.env._(
                    "The chart has no IVA withholdings account (%s).",
                    WITHHOLDING_ACCOUNT_CODE,
                )
            )
        return account

    def _receivable_account(self):
        if self.invoice_id:
            line = self.invoice_id.line_ids.filtered(
                lambda move_line: move_line.account_id.account_type
                == "asset_receivable"
            )[:1]
            if line:
                return line.account_id
        account = self.partner_id.with_company(
            self.company_id
        ).property_account_receivable_id
        if not account:
            raise UserError(
                self.env._("The withholding agent has no receivable account.")
            )
        return account

    def _journal(self):
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type", "=", "general"),
            ],
            limit=1,
        )
        if not journal:
            raise UserError(self.env._("The company has no miscellaneous journal."))
        return journal

    def _create_move(self):
        self.ensure_one()
        amount = self.currency_id.round(self.amount)
        receivable = self._receivable_account()
        return self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self._journal().id,
                "date": self.date,
                "ref": self.number,
                "company_id": self.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": self._withholding_account().id,
                            "partner_id": self.partner_id.id,
                            "name": self.number,
                            "debit": amount,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": receivable.id,
                            "partner_id": self.partner_id.id,
                            "name": self.number,
                            "debit": 0.0,
                            "credit": amount,
                        },
                    ),
                ],
            }
        )

    def _reconcile_invoice(self, move):
        self.ensure_one()
        if not self.invoice_id:
            return
        receivable = move.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        open_lines = self.invoice_id.line_ids.filtered(
            lambda line: line.account_id == receivable.account_id
            and not line.reconciled
        )
        if receivable and open_lines:
            (open_lines + receivable).reconcile()
