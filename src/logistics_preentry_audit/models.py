from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any, Optional


@dataclass
class Evidence:
    source: str
    detail: str


@dataclass
class LineItem:
    raw_name: str
    normalized_name: Optional[str]
    quantity: Optional[str]
    unit: Optional[str]
    unit_price: Optional[str]
    amount: Optional[str]
    raw_source_ref: str
    gross_weight: Optional[str] = None
    net_weight: Optional[str] = None


@dataclass
class SourceRecord:
    document_type: str
    document_profile: str
    source_path: str
    order_numbers: list[str] = field(default_factory=list)
    iv_no: Optional[str] = None
    consignee: Optional[str] = None
    shipper_or_seller: Optional[str] = None
    carton_count: Optional[str] = None
    gross_weight: Optional[str] = None
    net_weight: Optional[str] = None
    total_quantity: Optional[str] = None
    total_amount: Optional[str] = None
    currency: Optional[str] = None
    line_items: list[LineItem] = field(default_factory=list)
    raw_fields: dict[str, Any] = field(default_factory=dict)
    normalized_fields: dict[str, Any] = field(default_factory=dict)
    source_evidence: list[Evidence] = field(default_factory=list)


@dataclass
class Failure:
    reason_code: str
    human_message: str
    source_evidence: list[Evidence] = field(default_factory=list)


@dataclass
class ComparisonResult:
    name: str
    status: str
    compared_sources: list[str]
    raw_values: dict[str, Any]
    normalized_values: dict[str, Any]
    comparison_rule: str
    decision_reason: str
    source_evidence: list[Evidence] = field(default_factory=list)


@dataclass
class AuditResult:
    audit_case_id: str
    input_file: str
    resolution_trace: list[str]
    records: dict[str, SourceRecord]
    field_comparisons: list[ComparisonResult]
    line_item_comparisons: list[ComparisonResult]
    failures: list[Failure]
    summary: dict[str, Any]



def to_dict(value: Any) -> Any:
    if is_dataclass(value):
        return {k: to_dict(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {k: to_dict(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_dict(v) for v in value]
    return value
