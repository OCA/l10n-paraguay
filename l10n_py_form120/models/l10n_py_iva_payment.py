# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

PAYABLE_ACCOUNT_CODE = "2.01.03.01.02"


class L10nPyIvaPayment(models.Model):
    """Payment guide for the VAT due on one Form 120.

    The amount is the total printed on the guide. Posting debits IVA payable
    and credits the bank, which is the history of what was paid.
    """

    _name = "l10n_py.iva.payment"
    _description = "IVA payment guide"
    _order = "date desc, id desc"
    _rec_name = "number"

    number = fields.Char(string="Guide number", required=True)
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
    form120_id = fields.Many2one(
        "l10n_py.form120",
        string="Form 120",
        required=True,
        domain="[('company_id', '=', company_id)]",
    )
    amount = fields.Monetary(required=True)
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank journal",
        required=True,
        domain="[('company_id', '=', company_id), ('type', 'in', ('bank', 'cash'))]",
        default=lambda self: self._default_journal(),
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
        "A payment guide with this number already exists.",
    )
    _form_unique = models.Constraint(
        "unique(form120_id)",
        "This Form 120 already has a payment guide.",
    )

    @api.model
    def _default_journal(self):
        return self.env["account.journal"].search(
            [
                ("company_id", "=", self.env.company.id),
                ("type", "=", "bank"),
            ],
            limit=1,
        )

    @api.onchange("form120_id")
    def _onchange_form120_id(self):
        if self.form120_id:
            self.amount = self.form120_id.tax_to_pay

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.currency_id.compare_amounts(rec.amount, 0) <= 0:
                raise ValidationError(self.env._("The guide amount must be positive."))

    @api.constrains("form120_id", "company_id")
    def _check_form(self):
        for rec in self:
            if rec.form120_id.company_id != rec.company_id:
                raise ValidationError(
                    self.env._("The Form 120 does not belong to this company.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        try:
            with self.env.cr.savepoint():
                return super().create(vals_list)
        except IntegrityError as err:
            self._raise_unique(err)

    def write(self, vals):
        if not self.env.context.get("l10n_py_payment_force") and any(
            rec.state == "posted" for rec in self
        ):
            raise UserError(self.env._("A posted payment guide cannot be changed."))
        try:
            with self.env.cr.savepoint():
                return super().write(vals)
        except IntegrityError as err:
            self._raise_unique(err)

    def _raise_unique(self, err):
        message = str(err)
        if "l10n_py_iva_payment_form_unique" in message:
            raise ValidationError(
                self.env._("This Form 120 already has a payment guide.")
            ) from err
        if "l10n_py_iva_payment_number_unique" in message:
            raise ValidationError(
                self.env._("A payment guide with this number already exists.")
            ) from err
        raise err

    def action_post(self):
        for rec in self:
            if rec.state == "posted":
                continue
            move = rec._create_move()
            move.action_post()
            rec.with_context(l10n_py_payment_force=True).write(
                {"move_id": move.id, "state": "posted"}
            )
        return True

    def action_draft(self):
        for rec in self:
            move = rec.move_id
            if move:
                if move.state == "posted":
                    move.button_draft()
                move.unlink()
            rec.with_context(l10n_py_payment_force=True).write(
                {"move_id": False, "state": "draft"}
            )
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        if any(rec.state == "posted" for rec in self):
            raise UserError(self.env._("A posted payment guide cannot be changed."))

    def _payable_account(self):
        account = self.env["account.account"].search(
            [
                ("company_ids", "in", self.company_id.id),
                ("code", "=", PAYABLE_ACCOUNT_CODE),
            ],
            limit=1,
        )
        if not account:
            raise UserError(
                self.env._(
                    "The chart has no IVA payable account (%s).",
                    PAYABLE_ACCOUNT_CODE,
                )
            )
        return account

    def _create_move(self):
        self.ensure_one()
        bank = self.journal_id.default_account_id
        if not bank:
            raise UserError(self.env._("The bank journal has no default account."))
        amount = self.currency_id.round(self.amount)
        return self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.journal_id.id,
                "date": self.date,
                "ref": self.number,
                "company_id": self.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": self._payable_account().id,
                            "name": self.number,
                            "debit": amount,
                            "credit": 0.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "account_id": bank.id,
                            "name": self.number,
                            "debit": 0.0,
                            "credit": amount,
                        },
                    ),
                ],
            }
        )
