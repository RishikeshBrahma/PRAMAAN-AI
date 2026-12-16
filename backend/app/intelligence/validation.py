from typing import Literal

import pint

from pydantic import Field, model_validator

from app.intelligence.normalization import UNITS
from app.intelligence.schemas import FieldSpec, FrozenModel, Observation, RuleResult


class RuleSpec(FrozenModel):
    id: Literal['required', 'source', 'range', 'rectangle_area', 'tolerance']
    version: int = Field(default=1, ge=1, le=1)
    inputs: tuple[str, ...] = Field(min_length=1)
    minimum: float | None = None
    maximum: float | None = None
    tolerance: float = Field(default=0, ge=0)

    @model_validator(mode='after')
    def validate_configuration(self):
        expected = 2 if self.id in {'rectangle_area', 'tolerance'} else 1 if self.id in {'source', 'range'} else None
        if expected is not None and len(self.inputs) != expected:
            raise ValueError('Incorrect rule input count')
        if self.id == 'range' and (self.minimum is None and self.maximum is None or
                                   self.minimum is not None and self.maximum is not None and self.minimum > self.maximum):
            raise ValueError('Invalid range bounds')
        return self


def validate(rule: RuleSpec, canonical: dict[str, Observation], fields: dict[str, FieldSpec]) -> RuleResult:
    def result(outcome, reason, value=None):
        return RuleResult(rule_id=rule.id, version=rule.version, outcome=outcome,
                          inputs=rule.inputs, value=value, reason=reason)

    if any(key not in canonical for key in rule.inputs):
        return result('unknown', 'Inputs require confirmation or clarification.')
    items = [canonical[key] for key in rule.inputs]
    if rule.id == 'required':
        return result('pass', 'Required inputs are confirmed.')
    if rule.id == 'source':
        if len(items) != 1:
            return result('unknown', 'Source rule requires one field.')
        allowed = fields[rule.inputs[0]].source_modalities
        if not allowed:
            return result('unknown', 'No source modalities configured.')
        return result('pass' if set(allowed) <= {s.modality for s in items[0].sources} else 'fail', 'Source modality checked.')
    if rule.id == 'range':
        if len(items) != 1 or not isinstance(items[0].normalized_value, (int, float)):
            return result('unknown', 'Numeric input required.')
        value = items[0].normalized_value
        if rule.minimum is None and rule.maximum is None:
            return result('unknown', 'Range bounds are not configured.')
        ok = (rule.minimum is None or value >= rule.minimum) and (rule.maximum is None or value <= rule.maximum)
        return result('pass' if ok else 'fail', 'Range checked.', value)
    if rule.id == 'tolerance':
        if len(items) != 2 or items[0].unit != items[1].unit or not all(isinstance(i.normalized_value, (int, float)) for i in items):
            return result('unknown', 'Two comparable numeric inputs required.')
        ok = abs(items[0].normalized_value - items[1].normalized_value) <= rule.tolerance
        return result('pass' if ok else 'fail', 'Tolerance checked.')
    if rule.id == 'rectangle_area':
        if len(items) != 2:
            return result('unknown', 'Two lengths required.')
        if any(fields[key].require_context for key in rule.inputs):
            contexts = [i.context for i in items]
            if any(not c.asset_id or not c.period for c in contexts) or len({(c.asset_id, c.period) for c in contexts}) != 1:
                return result('unknown', 'Matching asset and period required.')
        try:
            lengths = [UNITS.Quantity(i.normalized_value, i.unit).to('meter') for i in items]
            if any(x.magnitude < 0 for x in lengths):
                return result('fail', 'Negative length.')
            area = float((lengths[0] * lengths[1]).to('meter ** 2').magnitude)
            return result('pass', 'Area derived in square meters.', area)
        except (ValueError, TypeError, pint.errors.PintError):
            return result('unknown', 'Compatible lengths required.')
    return result('unknown', 'Unsupported rule.')
