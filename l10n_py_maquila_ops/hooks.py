# Copyright 2026 KMEE
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    _sync_maquila_fiscal_maps(env)


def _sync_maquila_fiscal_maps(env):
    """Map positive IVA rates to 0% on the maquila fiscal positions."""
    mapping = (
        ("l10n_py_maquila_ops.fiscal_position_maquila_export", "sale"),
        ("l10n_py_maquila_ops.fiscal_position_maquila_admission", "purchase"),
    )
    for xmlid, tax_use in mapping:
        fp = env.ref(xmlid, raise_if_not_found=False)
        if fp:
            fp._l10n_py_ensure_iva_zero_maps(tax_use)
