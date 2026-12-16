import math
from dataclasses import dataclass

import pint
from pydantic import JsonValue

from app.intelligence.schemas import Context, FieldSpec, SUPPORTED_UNITS

UNITS = pint.UnitRegistry(autoconvert_offset_to_baseunit=False)


@dataclass(frozen=True)
class Normalized:
    value: JsonValue
    unit: str | None
    error: str | None = None


def normalize(raw: JsonValue, unit: str | None, field: FieldSpec) -> Normalized:
    if raw is None:
        return Normalized(None, None, 'missing_value')
    if field.kind == 'text':
        if not isinstance(raw, str) or unit:
            return Normalized(None, None, 'invalid_text')
        value = ' '.join(raw.split())
        return Normalized(value, None) if value else Normalized(None, None, 'missing_value')
    if isinstance(raw, bool) or not isinstance(raw, (float, int)) or not math.isfinite(raw):
        return Normalized(None, None, 'invalid_number')
    if bool(unit) != bool(field.unit):
        return Normalized(None, None, 'unit_required_or_unexpected')
    if not unit:
        return Normalized(float(raw), None)
    if unit not in SUPPORTED_UNITS or field.unit not in SUPPORTED_UNITS:
        return Normalized(None, None, 'unsupported_unit')
    try:
        # Unit expressions are bounded by the API and parsed by Pint, never evaluated as code.
        source = UNITS.Unit(unit)
        target = UNITS.Unit(field.unit)
        value = float(UNITS.Quantity(raw, source).to(target).magnitude)
        if not math.isfinite(value):
            return Normalized(None, None, 'invalid_number')
        return Normalized(value, str(field.unit))
    except (pint.errors.PintError, ValueError, TypeError, ZeroDivisionError):
        return Normalized(None, None, 'incompatible_unit')


def comparable(left: Context, right: Context, required: bool) -> bool:
    a, b = left.model_dump(), right.model_dump()
    if required and (not all(a.values()) or not all(b.values())):
        return False
    return a == b
