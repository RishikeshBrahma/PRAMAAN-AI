from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

Modality = Literal['audio', 'image', 'document', 'text']
SUPPORTED_UNITS = frozenset({'m', 'cm', 'mm', 'km', 'ft', 'in', 'm ** 2', 'cm ** 2',
                             'kg', 'g', 's', 'min', 'h', 'kWh', 'Wh'})


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid', allow_inf_nan=False)


class Context(FrozenModel):
    asset_id: str | None = None
    measurement_type: str | None = None
    period: str | None = None


class Source(FrozenModel):
    evidence_id: UUID
    modality: Modality
    locator: str | None = Field(default=None, max_length=300)


class ImageRegion(FrozenModel):
    # Pixel coordinates in the original decoded image.
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class PageRegion(FrozenModel):
    # PyMuPDF page coordinates in points, with a top-left origin.
    x0: float = Field(ge=0)
    y0: float = Field(ge=0)
    x1: float = Field(gt=0)
    y1: float = Field(gt=0)

    @model_validator(mode='after')
    def ordered(self):
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError('Invalid page region')
        return self


class ExtractionProvenance(FrozenModel):
    evidence_id: UUID
    method: Literal['ocr', 'vision', 'pdf_text', 'pdf_ocr', 'document_llm']
    model: str = Field(min_length=1, max_length=80)
    prompt_version: str
    region: ImageRegion | None = None
    ocr_confidence: float | None = Field(default=None, ge=0, le=1)
    recognized_text: str | None = Field(default=None, max_length=2000, repr=False)
    page_number: int | None = Field(default=None, ge=1)
    page_region: PageRegion | None = None


class FieldSpec(FrozenModel):
    key: str = Field(min_length=1, max_length=100)
    required: bool = True
    kind: Literal['text', 'number'] = 'text'
    unit: str | None = None
    source_modalities: tuple[Modality, ...] = ()
    require_context: bool = False
    prerequisites: tuple[str, ...] = ()
    tolerance: float = Field(default=0, ge=0)

    @model_validator(mode='after')
    def validate_unit(self):
        if self.unit and (self.kind != 'number' or self.unit not in SUPPORTED_UNITS):
            raise ValueError('Field unit is unsupported')
        return self


class Observation(FrozenModel):
    id: UUID
    field_key: str
    raw_value: JsonValue
    normalized_value: JsonValue = None
    unit: str | None = None
    raw_unit: str | None = None
    status: Literal['unconfirmed', 'confirmed', 'conflicting', 'invalid', 'superseded']
    revision: int = Field(ge=1)
    sources: tuple[Source, ...]
    context: Context = Field(default_factory=Context)
    supersedes_id: UUID | None = None
    resolution_reason: str | None = None
    source_quality: tuple[str, ...] = ()
    provenance: ExtractionProvenance | None = None


class ObservationInput(FrozenModel):
    field_key: str = Field(min_length=1, max_length=100)
    raw_value: JsonValue
    unit: str | None = Field(default=None, max_length=80)
    context: Context = Field(default_factory=Context)
    sources: tuple[Source, ...] = Field(min_length=1, max_length=20)


class Confirmation(FrozenModel):
    observation_id: UUID
    expected_revision: int = Field(ge=1)
    decision: Literal['confirm', 'correct']
    corrected_value: JsonValue = None
    reason: str | None = Field(default=None, max_length=1000)


class Graph(FrozenModel):
    nodes: list[dict]
    edges: list[dict]


class RuleResult(FrozenModel):
    rule_id: str
    version: int
    outcome: Literal['pass', 'fail', 'unknown']
    inputs: tuple[str, ...]
    value: JsonValue = None
    reason: str


class Issue(FrozenModel):
    code: str
    field_key: str
    observation_ids: tuple[UUID, ...] = ()


class Assessment(FrozenModel):
    level: Literal['unknown', 'low', 'medium', 'high']
    signals: tuple[str, ...]


class PlanningEntry(FrozenModel):
    action_id: str
    weight: float
    urgency: float
    impact: float
    cost: float
    eligible: bool
    reason: str
    score: float | None = None


class PlanningTrace(FrozenModel):
    selected_id: str | None = None
    entries: tuple[PlanningEntry, ...] = ()


class Snapshot(FrozenModel):
    graph: Graph
    rules: tuple[RuleResult, ...]
    issues: tuple[Issue, ...]
    confidence: dict[str, Assessment]
    canonical: dict[str, UUID]
    planning: PlanningTrace | None = None
