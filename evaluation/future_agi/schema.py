from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VERSION = '1.0.0'
CATEGORY_COUNTS = {'multilingual_speech': 10, 'observation_extraction': 8,
                   'missing_evidence': 6, 'contradictions': 6, 'image_quality': 5,
                   'privacy_safety': 5, 'provider_fallback': 5, 'workflow_integrity': 5}


class Case(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: str
    category: Literal['multilingual_speech', 'observation_extraction', 'missing_evidence',
                      'contradictions', 'image_quality', 'privacy_safety',
                      'provider_fallback', 'workflow_integrity']
    input: dict
    expected_output: dict
    evaluation_criteria: list[str] = Field(min_length=1)
    required_execution_mode: Literal['deterministic', 'mock_adapter', 'real_inference']
    dataset_version: str = VERSION


class Result(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: str
    category: str
    actual_output: dict | None
    status: Literal['pass', 'fail', 'skipped']
    execution_mode: Literal['deterministic', 'mock_adapter', 'pending_real_inference']
    latency_ms: float = Field(ge=0)
    trace_id: str | None = None
    trace_scope: Literal['local_correlation', 'unavailable'] = 'unavailable'
    failure_reason: str | None = None
    dataset_version: str
    application_version: str
    criteria: dict[str, bool] = Field(default_factory=dict)
