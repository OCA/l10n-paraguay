# l10n_py_base/validators/ruc_validator.py

"""RUC validation helpers for Paraguay.

The check digit is computed by ``python-stdnum`` (``stdnum.py.ruc``), which
implements the modulo 11 algorithm published by the SET and is already used by
``base_vat`` for Paraguayan partners.
"""

import logging

from stdnum.exceptions import (
    InvalidChecksum,
    InvalidFormat,
    InvalidLength,
    ValidationError,
)
from stdnum.py import ruc as stdnum_ruc

_logger = logging.getLogger(__name__)

# A RUC has at most 9 digits, the last one being the check digit.
MAX_RUC_LENGTH = 9


class RUCValidator:
    """Validate and format Paraguayan RUC numbers."""

    @classmethod
    def validate(cls, ruc):
        """Validate a full RUC, check digit included.

        Args:
            ruc (str): RUC to validate, with or without the dash.

        Returns:
            tuple: (is_valid, error_message)
        """
        if not ruc:
            return False, "RUC is required."

        number = stdnum_ruc.compact(ruc)
        try:
            stdnum_ruc.validate(number)
        except InvalidFormat:
            return False, "Invalid RUC format. Use: NNNNNNNN-D or NNNNNNNND"
        except InvalidLength:
            return (
                False,
                f"A RUC has at most {MAX_RUC_LENGTH} digits, "
                "including the check digit.",
            )
        except InvalidChecksum:
            expected = stdnum_ruc.calc_check_digit(number[:-1])
            return (
                False,
                f"Invalid check digit. Expected: {expected}, received: {number[-1]}",
            )
        except ValidationError:
            return False, "Invalid RUC."

        return True, ""

    @classmethod
    def _calculate_check_digit(cls, ruc_number):
        """Return the check digit for a RUC given without it.

        Args:
            ruc_number (str): RUC number without the check digit.

        Returns:
            int: check digit computed with the SET modulo 11 algorithm.
        """
        number = stdnum_ruc.compact(ruc_number or "")
        return int(stdnum_ruc.calc_check_digit(number))

    @classmethod
    def _split_base_and_dv(cls, ruc):
        """Return ``(base, check_digit)`` when the split is unambiguous.

        A hyphen, or exactly 9 digits without one, means the last digit is the
        check digit. Anything shorter without a hyphen is left unsplit: the
        last digit is not treated as a check digit, and a new one is not
        appended. ``l10n_py_ruc`` is a base and must use :meth:`format_base`.
        """
        raw = ruc or ""
        number = stdnum_ruc.compact(raw)
        if not number.isdigit():
            return None, None
        if "-" in raw or len(number) == MAX_RUC_LENGTH:
            return number[:-1], number[-1]
        return None, None

    @classmethod
    def vat_needs_hyphen(cls, ruc):
        """A VAT without a hyphen is only accepted when it has 9 digits."""
        raw = ruc or ""
        number = stdnum_ruc.compact(raw)
        return bool(
            number.isdigit() and "-" not in raw and len(number) != MAX_RUC_LENGTH
        )

    @classmethod
    def format_ruc(cls, ruc, include_dv=True):
        """Format a VAT RUC as ``NNNNNNNN-D`` when the split is unambiguous.

        Args:
            ruc (str): RUC in any format.
            include_dv (bool): whether to return the check digit as well.

        Returns:
            str: formatted RUC, or the original value when it must keep its
            hyphen (or when it is not numeric).
        """
        base, check_digit = cls._split_base_and_dv(ruc)
        if not base:
            return ruc
        return f"{base}-{check_digit}" if include_dv else base

    @classmethod
    def format_base(cls, ruc):
        """Format ``l10n_py_ruc``: the whole value is the base.

        The check digit is computed. The value is never split, even when its
        last digit happens to be a valid check digit of the rest.
        """
        number = stdnum_ruc.compact(ruc or "")
        if not number.isdigit():
            return ruc
        return f"{number}-{stdnum_ruc.calc_check_digit(number)}"

    @classmethod
    def get_ruc_number(cls, ruc):
        """Return the RUC without its check digit.

        Numbers whose check digit does not match are returned unchanged, since
        no assumption can be made about which part is the base.
        """
        base, _check_digit = cls._split_base_and_dv(ruc)
        if base:
            return base
        number = stdnum_ruc.compact(ruc or "")
        return number if number.isdigit() else ""

    @classmethod
    def get_check_digit(cls, ruc):
        """Return the check digit of a RUC as a string."""
        return str(cls._calculate_check_digit(cls.get_ruc_number(ruc)))

    @classmethod
    def is_valid_format(cls, ruc):
        """Check the shape of a RUC without validating the check digit."""
        if not ruc:
            return False

        number = stdnum_ruc.compact(ruc)
        return number.isdigit() and 2 <= len(number) <= MAX_RUC_LENGTH

    @classmethod
    def normalize(cls, ruc):
        """Return the RUC in the standard ``NNNNNNNN-D`` presentation."""
        if not ruc:
            return ""

        is_valid, error = cls.validate(ruc)
        if not is_valid:
            _logger.warning("Invalid RUC: %s - %s", ruc, error)
            return ruc

        return stdnum_ruc.format(ruc)
