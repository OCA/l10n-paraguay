# l10n_py_edi_base/wizard/l10n_py_edi_cancel_wizard.py

from odoo import api, fields, models
from odoo.exceptions import UserError


class EDICancelWizard(models.TransientModel):
    _name = "l10n_py.edi.cancel.wizard"
    _description = "Wizard para cancelar documento EDI"

    invoice_id = fields.Many2one("account.move", string="Factura", required=True)
    motive = fields.Text(string="Motivo de Cancelación", required=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if self.env.context.get("active_id"):
            res["invoice_id"] = self.env.context["active_id"]
        return res

    def action_cancel(self):
        """Cancelar documento EDI usando el mismo plazo que action_cancel_edi."""
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(self.env._("No se seleccionó una factura"))
        self.invoice_id.action_cancel_edi(reason=self.motive)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Cancelación Exitosa"),
                "message": self.env._("El documento ha sido cancelado"),
                "type": "success",
                "sticky": False,
            },
        }
