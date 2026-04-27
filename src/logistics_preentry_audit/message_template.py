from __future__ import annotations

from typing import Any


FIELD_LABELS = {
    "iv_no": "IV NO / 合同协议号",
    "carton_count": "总箱数",
    "gross_weight": "毛重",
    "net_weight": "净重",
    "total_quantity": "总数量",
    "total_amount": "总金额",
    "consignee": "收货人",
    "shipper_or_seller": "发货人 / 销售方",
}

SOURCE_LABELS = {
    "preentry": "预录单",
    "excel": "报关明细",
    "customs_pdf": "报关资料",
}


def build_completion_message(result: dict[str, Any]) -> str:
    summary = result.get("summary", {})
    status = summary.get("status", "unknown")
    status_label = {
        "pass": "通过",
        "pass_with_warnings": "通过（有提示）",
        "fail": "存在差异",
        "error": "核对异常",
    }.get(status, status)

    records = result.get("records", {})
    preentry = records.get("preentry", {})
    excel = records.get("excel", {})
    orders = preentry.get("order_numbers") or excel.get("order_numbers") or []
    iv_no = preentry.get("iv_no") or excel.get("iv_no") or "-"

    field_comparisons = result.get("field_comparisons", [])
    line_item_comparisons = result.get("line_item_comparisons", [])
    diff_lines = _collect_diff_lines(field_comparisons, line_item_comparisons, result.get("failures", []))

    lines: list[str] = [
        "【物流预录单核对结果】",
        f"结论：{status_label}",
        f"处理建议：{_advice_text(status)}",
        "",
        "核对摘要：",
        f"- 订单号：{', '.join(orders) if orders else '-'}",
        f"- IV NO / 合同号：{iv_no}",
    ]

    lines.extend(_format_summary_fields(field_comparisons))
    lines.append(f"- 商品明细：{_line_item_count_text(line_item_comparisons)}")

    lines.extend(["", "商品明细："])
    lines.extend(_format_line_item_details(line_item_comparisons))

    lines.extend(["", "差异项："])
    if diff_lines:
        lines.extend(diff_lines)
    else:
        lines.append("- 无")

    return "\n".join(lines)
def _collect_diff_lines(
    field_comparisons: list[dict[str, Any]],
    line_item_comparisons: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> list[str]:
    diffs: list[str] = []
    for comparison in field_comparisons:
        if comparison.get("status") == "mismatch":
            diffs.append(f"- {FIELD_LABELS.get(comparison.get('name', ''), comparison.get('name', ''))}不一致")
        elif comparison.get("status") == "warning":
            diffs.append(f"- {FIELD_LABELS.get(comparison.get('name', ''), comparison.get('name', ''))}未提取到稳定值")
    for index, comparison in enumerate(line_item_comparisons, start=1):
        if comparison.get("status") not in {"matched_exact", "matched_normalized", "matched_by_aggregation"}:
            status = comparison.get("status")
            status_label = {
                "ambiguous": "存在歧义，需人工复核",
                "missing_in_preentry": "报关资料有，预录单未匹配",
                "missing_in_customs": "预录单有，报关资料未匹配",
                "unmatched": "未匹配",
                "mismatch": "不一致",
            }.get(status, str(status))
            diffs.append(f"- 明细{index}（{comparison.get('name', '-') }）：{status_label}")
    for failure in failures:
        code = failure.get("reason_code")
        if code:
            human_message = failure.get("human_message")
            diffs.append(f"- 异常：{human_message or code}")
    return diffs


def _pick_first_value(values: dict[str, Any]) -> str | None:
    for source_key in ("preentry", "excel", "customs_pdf"):
        value = values.get(source_key)
        if value not in (None, "", []):
            return _stringify(value)
    return None


def _stringify(value: Any) -> str:
    if isinstance(value, dict):
        return ", ".join(f"{k}={v}" for k, v in value.items() if v not in (None, "", []))
    if isinstance(value, list):
        return "; ".join(_stringify(item) for item in value)
    return str(value)


def _line_value_text(item: Any, weight_mode: str = "single") -> str:
    if not isinstance(item, dict):
        return _stringify(item)
    parts = []
    if item.get("quantity") not in (None, ""):
        parts.append(f"数量 {item['quantity']}")
    parts.extend(_line_weight_parts(item, weight_mode))
    if item.get("unit_price") not in (None, ""):
        parts.append(f"单价 {item['unit_price']}")
    if item.get("amount") not in (None, ""):
        parts.append(f"金额 {item['amount']}")
    return "，".join(parts)


def _line_weight_parts(item: dict[str, Any], weight_mode: str) -> list[str]:
    gross = item.get("gross_weight")
    net = item.get("net_weight")
    if weight_mode == "gross_net":
        parts = []
        if gross not in (None, ""):
            parts.append(f"毛重 {gross}")
        if net not in (None, ""):
            parts.append(f"净重 {net}")
        return parts
    if net not in (None, ""):
        return [f"重量 {net}"]
    if gross not in (None, ""):
        return [f"重量 {gross}"]
    return []


def _advice_text(status: str) -> str:
    return {
        "pass": "可继续后续流程",
        "pass_with_warnings": "请关注提示项后继续后续流程",
        "fail": "请先核对差异项，再决定是否继续",
        "error": "请先排查异常原因",
    }.get(status, "请人工复核")


def _comparison_map(field_comparisons: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {comparison.get("name", ""): comparison for comparison in field_comparisons}


def _field_summary_text(comparison: dict[str, Any] | None, combined_label: str | None = None) -> str:
    if not comparison:
        return f"{combined_label or '-'}：未提取"
    status = comparison.get("status")
    normalized_values = comparison.get("normalized_values", {})
    raw_values = comparison.get("raw_values", {})
    label = combined_label or FIELD_LABELS.get(comparison.get("name", ""), comparison.get("name", ""))

    if status == "match":
        sample_value = _pick_first_value(normalized_values) or _pick_first_value(raw_values) or "-"
        return f"{label}：{sample_value}"
    if status == "warning":
        return f"{label}：未提取到稳定值"
    return f"{label}：不一致"


def _format_summary_fields(field_comparisons: list[dict[str, Any]]) -> list[str]:
    comparison_map = _comparison_map(field_comparisons)
    gross = comparison_map.get("gross_weight")
    net = comparison_map.get("net_weight")
    consignee = comparison_map.get("consignee")
    shipper = comparison_map.get("shipper_or_seller")

    lines = [
        f"- {_field_summary_text(comparison_map.get('carton_count'), '箱数')}",
        f"- 毛重/净重：{_paired_field_value(gross, net)}",
        f"- 总数量/总金额：{_paired_field_value(comparison_map.get('total_quantity'), comparison_map.get('total_amount'))}",
        f"- 收货人/发货人：{_paired_party_value(consignee, shipper)}",
    ]
    return lines


def _paired_field_value(left: dict[str, Any] | None, right: dict[str, Any] | None) -> str:
    left_value = _pick_first_value((left or {}).get("normalized_values", {})) or _pick_first_value((left or {}).get("raw_values", {}))
    right_value = _pick_first_value((right or {}).get("normalized_values", {})) or _pick_first_value((right or {}).get("raw_values", {}))
    left_status = (left or {}).get("status")
    right_status = (right or {}).get("status")

    if left_status == "match" and right_status == "match":
        return f"{left_value or '-'} / {right_value or '-'}"
    if left_status == "warning" or right_status == "warning":
        return "未提取到稳定值"
    if left is None and right is None:
        return "未提取"
    return "不一致"


def _paired_party_value(consignee: dict[str, Any] | None, shipper: dict[str, Any] | None) -> str:
    consignee_status = (consignee or {}).get("status")
    shipper_status = (shipper or {}).get("status")
    if consignee_status == "match" and shipper_status == "match":
        return "一致"
    if consignee_status == "warning" or shipper_status == "warning":
        return "未提取到稳定值"
    if consignee is None and shipper is None:
        return "未提取"
    return "不一致"


def _line_item_count_text(line_item_comparisons: list[dict[str, Any]]) -> str:
    if not line_item_comparisons:
        return "未识别到可核对的商品明细"
    return f"共{len(line_item_comparisons)}条"


def _format_line_item_details(line_item_comparisons: list[dict[str, Any]]) -> list[str]:
    if not line_item_comparisons:
        return ["- 未识别到可核对的商品明细"]

    lines: list[str] = []
    for index, comparison in enumerate(line_item_comparisons, start=1):
        status = comparison.get("status")
        status_label = {
            "matched_exact": "一致",
            "matched_normalized": "一致",
            "matched_by_aggregation": "一致",
            "ambiguous": "存在歧义",
            "missing_in_preentry": "报关资料有，预录单未匹配",
            "missing_in_customs": "预录单有，报关资料未匹配",
            "unmatched": "未匹配",
            "mismatch": "不一致",
        }.get(status, str(status))
        raw_values = comparison.get("raw_values", {})
        name = comparison.get("name", f"明细{index}")
        preentry = raw_values.get("preentry")
        customs = raw_values.get("customs_pdf")
        baseline = preentry or customs
        line_text = _line_value_text(baseline, weight_mode="single" if preentry else "gross_net")
        if status in {"matched_exact", "matched_normalized", "matched_by_aggregation"}:
            lines.append(f"- 明细{index}（{name}）：{status_label}{f'；{line_text}' if line_text else ''}")
            continue

        lines.append(f"- 明细{index}（{name}）：{status_label}")
        if preentry:
            lines.append(f"  预录单：{_line_value_text(preentry, weight_mode='single')}")
        if customs:
            lines.append(f"  报关资料：{_line_value_text(customs, weight_mode='gross_net')}")
        candidates = raw_values.get("customs_pdf_candidates") or []
        for candidate_index, candidate in enumerate(candidates, start=1):
            lines.append(f"  报关资料候选{candidate_index}：{_line_value_text(candidate, weight_mode='gross_net')}")
    return lines
