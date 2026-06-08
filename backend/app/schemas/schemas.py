from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class DataSourceCreate(BaseModel):
    name: str
    description: str = ""
    connection_string: str


class DataSourceOut(BaseModel):
    id: int
    name: str
    description: str
    connection_string: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ScanRequest(BaseModel):
    source_id: int
    tables: Optional[list[str]] = None
    sample_size: int = 200


class ScanResultOut(BaseModel):
    id: int
    source_id: int
    table_name: str
    column_name: str
    sensitive_type: str
    confidence: float
    sample_values: list[str]
    scanned_at: datetime

    model_config = {"from_attributes": True}


class MaskingRuleCreate(BaseModel):
    source_id: int
    table_name: str
    column_name: str
    sensitive_type: str
    method: str = "irreversible"
    preserve_format: bool = True
    referential_group: Optional[str] = None


class MaskingRuleOut(BaseModel):
    id: int
    source_id: int
    table_name: str
    column_name: str
    sensitive_type: str
    method: str
    preserve_format: bool
    referential_group: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class MaskingTaskCreate(BaseModel):
    source_id: int
    rule_ids: list[int] = []
    output_prefix: str = "masked_"


class MaskingPreview(BaseModel):
    original: list[dict[str, Any]]
    masked: list[dict[str, Any]]
    rules_applied: list[str]


class PrivacyAnalysisRequest(BaseModel):
    source_id: int
    table_name: str
    quasi_identifiers: list[dict[str, str]]
    sensitive_column: Optional[str] = None
    target_k: int = 5


class PrivacyReportOut(BaseModel):
    id: int
    task_id: int
    k_anonymity: int
    l_diversity: int
    reidentification_risk: float
    quasi_identifiers: list[Any]
    equivalence_classes: list[Any]
    report_data: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class SyntheticRequest(BaseModel):
    source_id: int
    table_name: str
    row_count: int = 1000
    seed: int = 42
    constraints: list[dict[str, Any]] = []


class SyntheticResult(BaseModel):
    task_id: int
    row_count: int
    preview: list[dict[str, Any]]
    statistics: dict[str, Any]


class ComparisonResult(BaseModel):
    column_comparisons: dict[str, Any]
    correlation_comparison: Optional[dict[str, Any]] = None
