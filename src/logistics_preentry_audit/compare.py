from __future__ import annotations

from collections import defaultdict
from uuid import uuid4

from .models import AuditResult, ComparisonResult, Evidence, Failure, LineItem, SourceRecord
from .normalization import normalize_identifier, normalize_text

CORE_FIELDS = {"iv_no", "carton_count", "gross_weight", "net_weight", "total_quantity", "total_amount"}


def compare_records(input_file: str, preentry: SourceRecord, excel: SourceRecord, customs: SourceRecord, failures: list[Failure], resolution_trace: list[str]) -> AuditResult:
    field_comparisons = [
        _compare_identity("iv_no", {"preentry": preentry.iv_no, "excel": excel.iv_no, "customs_pdf": customs.iv_no}, core=True),
        _compare_numeric("carton_count", {"preentry": preentry.carton_count, "excel": excel.carton_count, "customs_pdf": customs.carton_count}, core=True),
        _compare_numeric("gross_weight", {"preentry": preentry.gross_weight, "customs_pdf": customs.gross_weight}, core=True),
        _compare_numeric("net_weight", {"preentry": preentry.net_weight, "customs_pdf": customs.net_weight}, core=True),
        _compare_numeric("total_quantity", {"preentry": preentry.total_quantity, "customs_pdf": customs.total_quantity}, core=True),
        _compare_numeric("total_amount", {"preentry": preentry.total_amount, "customs_pdf": customs.total_amount}, core=True),
        _compare_text("consignee", {"preentry": preentry.consignee, "customs_pdf": customs.consignee}, core=False),
        _compare_text("shipper_or_seller", {"preentry": preentry.shipper_or_seller, "customs_pdf": customs.shipper_or_seller}, core=False),
    ]
    line_item_comparisons = compare_line_items(preentry.line_items, customs.line_items)
    field_failures = [comparison for comparison in field_comparisons if comparison.status == "mismatch" and comparison.name in CORE_FIELDS]
    field_warnings = [comparison for comparison in field_comparisons if comparison.status == "warning" and comparison.name in CORE_FIELDS]
    ambiguous_lines = [comparison for comparison in line_item_comparisons if comparison.status == "ambiguous"]
    mismatch_lines = [comparison for comparison in line_item_comparisons if comparison.status in {"value_mismatch", "missing_in_preentry", "missing_in_customs", "group_mismatch", "unmatchable"}]
    for comparison in field_failures:
        failures.append(Failure(reason_code="core_field_mismatch", human_message=f"Core field mismatch: {comparison.name}", source_evidence=comparison.source_evidence))
    for comparison in field_warnings:
        failures.append(Failure(reason_code="core_field_missing", human_message=f"Core field missing or incomplete: {comparison.name}", source_evidence=comparison.source_evidence))
    for comparison in ambiguous_lines:
        failures.append(Failure(reason_code="line_item_row_ambiguity", human_message=f"Ambiguous line-item match for {comparison.name}", source_evidence=comparison.source_evidence))
    for comparison in mismatch_lines:
        failures.append(Failure(reason_code="line_item_group_mismatch", human_message=f"Line-item mismatch for {comparison.name}", source_evidence=comparison.source_evidence))
    if any(f.reason_code.endswith("parse_failed") or f.reason_code in {"input_pdf_no_text_layer", "resolved_iv_no_missing_pdf"} for f in failures):
        overall = "error"
    elif any(f.reason_code in {"core_field_mismatch", "line_item_group_mismatch", "line_item_row_ambiguity", "cross_source_identity_conflict"} for f in failures):
        overall = "fail"
    elif failures:
        overall = "pass_with_warnings"
    else:
        overall = "pass"
    summary = {
        "status": overall,
        "field_matches": sum(1 for comparison in field_comparisons if comparison.status == "match"),
        "field_mismatches": sum(1 for comparison in field_comparisons if comparison.status == "mismatch"),
        "line_item_status_counts": _count_statuses(line_item_comparisons),
        "failure_codes": [failure.reason_code for failure in failures],
    }
    return AuditResult(
        audit_case_id=str(uuid4()),
        input_file=input_file,
        resolution_trace=resolution_trace,
        records={"preentry": preentry, "excel": excel, "customs_pdf": customs},
        field_comparisons=field_comparisons,
        line_item_comparisons=line_item_comparisons,
        failures=failures,
        summary=summary,
    )



def _count_statuses(results: list[ComparisonResult]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for result in results:
        counts[result.status] += 1
    return dict(counts)



def _compare_identity(name: str, values: dict[str, str | None], core: bool) -> ComparisonResult:
    normalized = {source: normalize_identifier(value) for source, value in values.items()}
    present = {value for value in normalized.values() if value}
    status = "match" if len(present) <= 1 else "mismatch"
    return ComparisonResult(
        name=name,
        status=status,
        compared_sources=list(values.keys()),
        raw_values=values,
        normalized_values=normalized,
        comparison_rule="normalized identifier equality",
        decision_reason="all non-empty identifiers normalize to the same value" if status == "match" else "normalized identifiers differ across sources",
        source_evidence=[Evidence(source=source, detail=f"{name}={value}") for source, value in values.items() if value],
    )



def _compare_numeric(name: str, values: dict[str, str | None], core: bool) -> ComparisonResult:
    present = {value for value in values.values() if value is not None}
    required_sources = [source for source in ("preentry", "customs_pdf") if source in values]
    missing_required = [source for source in required_sources if values.get(source) is None]
    if core and (not present or missing_required):
        status = "warning"
        reason = "required numeric value missing in one or more primary sources"
    else:
        status = "match" if len(present) <= 1 else "mismatch"
        reason = "all non-empty numeric values are equal after normalization" if status == "match" else "normalized numeric values differ across sources"
    return ComparisonResult(
        name=name,
        status=status,
        compared_sources=list(values.keys()),
        raw_values=values,
        normalized_values=values,
        comparison_rule="normalized numeric equality",
        decision_reason=reason,
        source_evidence=[Evidence(source=source, detail=f"{name}={value}") for source, value in values.items() if value is not None],
    )



def _compare_text(name: str, values: dict[str, str | None], core: bool) -> ComparisonResult:
    normalizer = normalize_identifier if name in {"consignee", "shipper_or_seller"} else normalize_text
    normalized = {source: normalizer(value) for source, value in values.items()}
    present = {value for value in normalized.values() if value}
    if not present:
        status = "warning"
        reason = "field missing in all compared sources"
    else:
        status = "match" if len(present) == 1 else "mismatch"
        reason = "all non-empty text values normalize to the same value" if status == "match" else "normalized text values differ across sources"
    return ComparisonResult(
        name=name,
        status=status,
        compared_sources=list(values.keys()),
        raw_values=values,
        normalized_values=normalized,
        comparison_rule="normalized text equality",
        decision_reason=reason,
        source_evidence=[Evidence(source=source, detail=f"{name}={value}") for source, value in values.items() if value],
    )



def compare_line_items(preentry_items: list[LineItem], customs_items: list[LineItem]) -> list[ComparisonResult]:
    results: list[ComparisonResult] = []
    customs_by_name: dict[str | None, list[LineItem]] = defaultdict(list)
    for item in customs_items:
        customs_by_name[item.normalized_name].append(item)
    matched_customs_refs: set[str] = set()

    for pre_item in preentry_items:
        candidates = customs_by_name.get(pre_item.normalized_name, [])
        exact = [item for item in candidates if item.quantity == pre_item.quantity and item.unit_price == pre_item.unit_price and item.amount == pre_item.amount]
        if len(exact) == 1:
            item = exact[0]
            matched_customs_refs.add(item.raw_source_ref)
            results.append(_line_result(pre_item.raw_name, "matched_exact", pre_item, item, "tuple equality after normalization"))
            continue
        if len(exact) > 1:
            results.append(_ambiguous_result(pre_item, candidates, "multiple exact matches after normalization"))
            continue
        loose = [item for item in candidates if item.quantity == pre_item.quantity and item.amount == pre_item.amount]
        if len(loose) == 1:
            item = loose[0]
            matched_customs_refs.add(item.raw_source_ref)
            results.append(_line_result(pre_item.raw_name, "matched_normalized", pre_item, item, "name + quantity + amount equality after normalization"))
            continue
        if len(candidates) > 1:
            same_group_qty = sum(int(item.quantity or "0") for item in candidates)
            same_group_amount = sum(float(item.amount or "0") for item in candidates)
            try:
                pre_qty = int(pre_item.quantity or "0")
                pre_amount = float(pre_item.amount or "0")
            except ValueError:
                pre_qty = -1
                pre_amount = -1.0
            if pre_qty == same_group_qty and abs(pre_amount - same_group_amount) < 0.0001:
                for item in candidates:
                    matched_customs_refs.add(item.raw_source_ref)
                results.append(_line_result(pre_item.raw_name, "matched_by_aggregation", pre_item, None, "grouped customs lines aggregate to the same quantity and amount"))
            else:
                results.append(_ambiguous_result(pre_item, candidates, "duplicate-name / many-to-many group could not be deterministically aligned"))
            continue
        if not candidates:
            results.append(_line_result(pre_item.raw_name, "missing_in_customs", pre_item, None, "no customs line with the same normalized name"))
        else:
            item = candidates[0]
            matched_customs_refs.add(item.raw_source_ref)
            results.append(_line_result(pre_item.raw_name, "value_mismatch", pre_item, item, "line exists but quantity/unit_price/amount do not all match"))

    for customs_item in customs_items:
        if customs_item.raw_source_ref not in matched_customs_refs:
            if not any(r.name == customs_item.raw_name and r.status in {"ambiguous", "matched_by_aggregation"} for r in results):
                results.append(_line_result(customs_item.raw_name, "missing_in_preentry", None, customs_item, "customs line has no matching pre-entry line"))
    return results



def _line_result(name: str, status: str, pre_item: LineItem | None, customs_item: LineItem | None, reason: str) -> ComparisonResult:
    raw_values = {
        "preentry": None if pre_item is None else _line_item_values(pre_item, normalized_name=False),
        "customs_pdf": None if customs_item is None else _line_item_values(customs_item, normalized_name=False),
    }
    normalized_values = {
        "preentry": None if pre_item is None else _line_item_values(pre_item, normalized_name=True),
        "customs_pdf": None if customs_item is None else _line_item_values(customs_item, normalized_name=True),
    }
    evidence = []
    if pre_item is not None:
        evidence.append(Evidence(source="preentry", detail=pre_item.raw_source_ref))
    if customs_item is not None:
        evidence.append(Evidence(source="customs_pdf", detail=customs_item.raw_source_ref))
    return ComparisonResult(
        name=name,
        status=status,
        compared_sources=[source for source, value in raw_values.items() if value is not None],
        raw_values=raw_values,
        normalized_values=normalized_values,
        comparison_rule="line-item deterministic matching",
        decision_reason=reason,
        source_evidence=evidence,
    )


def _line_item_values(item: LineItem, normalized_name: bool) -> dict[str, str | None]:
    return {
        "name": item.normalized_name if normalized_name else item.raw_name,
        "quantity": item.quantity,
        "unit_price": item.unit_price,
        "amount": item.amount,
        "gross_weight": item.gross_weight,
        "net_weight": item.net_weight,
    }



def _ambiguous_result(pre_item: LineItem, candidates: list[LineItem], reason: str) -> ComparisonResult:
    return ComparisonResult(
        name=pre_item.raw_name,
        status="ambiguous",
        compared_sources=["preentry", "customs_pdf"],
        raw_values={
            "preentry": _line_item_values(pre_item, normalized_name=False),
            "customs_pdf_candidates": [
                _line_item_values(item, normalized_name=False) for item in candidates
            ],
        },
        normalized_values={
            "preentry": _line_item_values(pre_item, normalized_name=True),
            "customs_pdf_candidates": [
                _line_item_values(item, normalized_name=True) for item in candidates
            ],
        },
        comparison_rule="line-item deterministic matching with explicit ambiguous status",
        decision_reason=reason,
        source_evidence=[Evidence(source="preentry", detail=pre_item.raw_source_ref)] + [Evidence(source="customs_pdf", detail=item.raw_source_ref) for item in candidates],
    )
