from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from .models import Evidence, LineItem, SourceRecord
from .normalization import normalize_decimal, normalize_identifier, normalize_integer, normalize_text

ORDER_RE = re.compile(r"BAZUS\d{9}")
IV_RE = re.compile(r"JYC[0-9\-]{8,}")


def _next_nonempty(lines: list[str], start: int) -> str | None:
    for index in range(start + 1, min(len(lines), start + 4)):
        if lines[index].strip():
            return lines[index].strip()
    return None


def _primary_segment(value: str | None) -> str | None:
    if value is None:
        return None
    segment = re.split(r"\s{2,}", value.strip())[0].strip()
    return segment or None



def extract_order_numbers(file_path: str | Path, text: str) -> list[str]:
    combined = f"{Path(file_path).name}\n{text}"
    compact = re.sub(r"\s+", "", combined)
    found = ORDER_RE.findall(combined) + ORDER_RE.findall(compact)
    unique: list[str] = []
    for value in found:
        if value not in unique:
            unique.append(value)
    return unique



def parse_preentry(text: str, source_path: str | Path, order_numbers: list[str]) -> SourceRecord:
    lines = text.splitlines()
    iv_no = None
    consignee = None
    shipper = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if "合同协议号" in stripped and iv_no is None:
            candidate = _next_nonempty(lines, index)
            if candidate:
                match = IV_RE.search(candidate)
                if match:
                    iv_no = match.group(0)
        elif stripped.startswith("境外收货人") and consignee is None:
            consignee = _primary_segment(_next_nonempty(lines, index))
        elif stripped.startswith("境内发货人") and shipper is None:
            shipper = _primary_segment(_next_nonempty(lines, index))
    totals_match = re.search(r"纸制或纤维板制盒/箱\s+(\d+)\s+([0-9.]+)\s+([0-9.]+)", text)
    quantity_amount_match = re.search(r"总价格：([0-9.,]+)USD\s+总数量：([0-9]+)个", text)
    line_items = _parse_preentry_items(lines)
    record = SourceRecord(
        document_type="preentry",
        document_profile="preentry_v1",
        source_path=str(source_path),
        order_numbers=order_numbers,
        iv_no=iv_no,
        consignee=consignee,
        shipper_or_seller=shipper,
        carton_count=normalize_integer(totals_match.group(1)) if totals_match else None,
        gross_weight=normalize_decimal(totals_match.group(2)) if totals_match else None,
        net_weight=normalize_decimal(totals_match.group(3)) if totals_match else None,
        total_amount=normalize_decimal(quantity_amount_match.group(1)) if quantity_amount_match else None,
        total_quantity=normalize_integer(quantity_amount_match.group(2)) if quantity_amount_match else None,
        currency="USD" if quantity_amount_match else None,
        line_items=line_items,
    )
    record.raw_fields = {
        "iv_no": iv_no,
        "carton_count": totals_match.group(1) if totals_match else None,
        "gross_weight": totals_match.group(2) if totals_match else None,
        "net_weight": totals_match.group(3) if totals_match else None,
        "total_amount": quantity_amount_match.group(1) if quantity_amount_match else None,
        "total_quantity": quantity_amount_match.group(2) if quantity_amount_match else None,
    }
    record.normalized_fields = {
        "iv_no": normalize_identifier(iv_no),
        "carton_count": record.carton_count,
        "gross_weight": record.gross_weight,
        "net_weight": record.net_weight,
        "total_amount": record.total_amount,
        "total_quantity": record.total_quantity,
        "consignee": normalize_text(consignee),
        "shipper_or_seller": normalize_text(shipper),
    }
    record.source_evidence = [
        Evidence(source=str(source_path), detail=f"orders={order_numbers}"),
        Evidence(source=str(source_path), detail=f"iv_no={iv_no}"),
        Evidence(source=str(source_path), detail=f"totals carton={record.carton_count}, gross={record.gross_weight}, net={record.net_weight}, qty={record.total_quantity}, amount={record.total_amount}"),
    ]
    return record



def _parse_preentry_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    header_index = next((i for i, line in enumerate(lines) if line.strip().startswith("项号")), None)
    if header_index is None:
        return items
    item_starts = [i for i in range(header_index + 1, len(lines)) if re.match(r"\s*\d+\s+\d{10}", lines[i])]
    item_starts.append(len(lines))
    for idx in range(len(item_starts) - 1):
        start = item_starts[idx]
        end = item_starts[idx + 1]
        block = lines[start:end]
        first = block[0]
        match = re.match(r"\s*(\d+)\s+(\d{10})(.+?)\s+([0-9.]+)\s*千克\s+([0-9.]+)\s+", first)
        if not match:
            continue
        name = match.group(3).strip()
        net_weight = normalize_decimal(match.group(4))
        unit_price = normalize_decimal(match.group(5))
        block_text = "\n".join(block)
        qty_match = re.search(r"([0-9]+)\s*个(?:\s*美元|\s+\S*美元)?", block_text)
        amount_match = re.search(r"(?:-\s*)?([0-9.]+)\s*\(CHN\)", block_text)
        items.append(
            LineItem(
                raw_name=name,
                normalized_name=normalize_text(name),
                quantity=normalize_integer(qty_match.group(1)) if qty_match else None,
                unit="PCS",
                unit_price=unit_price,
                amount=normalize_decimal(amount_match.group(1)) if amount_match else None,
                raw_source_ref=f"preentry-item-{match.group(1)}",
                net_weight=net_weight,
            )
        )
    return items



def parse_customs_pdf(text: str, source_path: str | Path) -> SourceRecord:
    lines = text.splitlines()
    iv_match = re.search(r"INV NO\.:\s*([A-Z0-9\-]+)", text)
    packing_totals = _extract_customs_packing_totals(text)
    total_amount = _extract_customs_total_amount(text)
    consignee = next((_primary_segment(lines[i + 1]) for i, line in enumerate(lines[:-1]) if line.startswith("TO. M/S.")), None)
    seller = next((_primary_segment(line) for line in lines if "上海锦语澄电子商务有限公司" in line), None)
    line_items = _parse_customs_invoice_items(text)
    record = SourceRecord(
        document_type="customs_pdf",
        document_profile="customs_dossier_v1",
        source_path=str(source_path),
        iv_no=iv_match.group(1) if iv_match else None,
        consignee=consignee,
        shipper_or_seller=seller,
        carton_count=normalize_integer(packing_totals["carton_count"]) if packing_totals else None,
        gross_weight=normalize_decimal(packing_totals["gross_weight"]) if packing_totals else None,
        net_weight=normalize_decimal(packing_totals["net_weight"]) if packing_totals else None,
        total_quantity=normalize_integer(packing_totals["total_quantity"]) if packing_totals else None,
        total_amount=normalize_decimal(total_amount) if total_amount else None,
        currency="USD" if total_amount else None,
        line_items=line_items,
    )
    record.raw_fields = {
        "iv_no": record.iv_no,
        "carton_count": packing_totals["carton_count"] if packing_totals else None,
        "gross_weight": packing_totals["gross_weight"] if packing_totals else None,
        "net_weight": packing_totals["net_weight"] if packing_totals else None,
        "total_quantity": packing_totals["total_quantity"] if packing_totals else None,
        "total_amount": total_amount,
    }
    record.normalized_fields = {
        "iv_no": normalize_identifier(record.iv_no),
        "carton_count": record.carton_count,
        "gross_weight": record.gross_weight,
        "net_weight": record.net_weight,
        "total_quantity": record.total_quantity,
        "total_amount": record.total_amount,
        "consignee": normalize_text(consignee),
        "shipper_or_seller": normalize_text(seller),
    }
    record.source_evidence = [
        Evidence(source=str(source_path), detail=f"iv_no={record.iv_no}"),
        Evidence(source=str(source_path), detail=f"totals carton={record.carton_count}, gross={record.gross_weight}, net={record.net_weight}, qty={record.total_quantity}, amount={record.total_amount}"),
    ]
    return record


def _extract_customs_packing_totals(text: str) -> dict[str, str] | None:
    for line in text.splitlines():
        if "TOTAL:" not in line:
            continue
        cleaned = re.sub(r"V+", " ", line)
        numbers = re.findall(r"[0-9,]+(?:\.[0-9]+)?", cleaned)
        if len(numbers) >= 5:
            return {
                "total_quantity": numbers[0],
                "carton_count": numbers[1],
                "gross_weight": numbers[2],
                "net_weight": numbers[3],
                "measurement": numbers[4],
            }
    return None


def _extract_customs_total_amount(text: str) -> str | None:
    for line in text.splitlines():
        if "TOTAL:" not in line or "US$" not in line:
            continue
        match = re.search(r"US\$([0-9,]+(?:\.[0-9]+)?)", line)
        if match:
            return match.group(1)
    return None


def parse_preentry_baiyue(text: str, source_path: str | Path) -> SourceRecord:
    compact_text = re.sub(r"\s+", "", text)
    iv_match = IV_RE.search(text)
    consignee_match = re.search(r"运输方式\(2\)(.*?)境外收货人", compact_text)
    shipper_match = re.search(r"出境关别\([0-9]+\)(.*?)境内发货人", compact_text)
    totals = _extract_baiyue_totals(text, compact_text)
    line_items = _parse_preentry_baiyue_items(text)
    total_quantity = sum(int(item.quantity or "0") for item in line_items) if line_items else None
    total_amount = None
    if line_items:
        amounts = [Decimal(item.amount) for item in line_items if item.amount is not None]
        if amounts:
            total_amount = normalize_decimal(sum(amounts))
    record = SourceRecord(
        document_type="preentry",
        document_profile="preentry_baiyue_v1",
        source_path=str(source_path),
        order_numbers=[],
        iv_no=iv_match.group(0) if iv_match else None,
        consignee=consignee_match.group(1) if consignee_match else None,
        shipper_or_seller=shipper_match.group(1) if shipper_match else None,
        carton_count=normalize_integer(totals["carton_count"]) if totals else None,
        gross_weight=normalize_decimal(totals["gross_weight"]) if totals else None,
        net_weight=normalize_decimal(totals["net_weight"]) if totals else None,
        total_quantity=normalize_integer(total_quantity) if total_quantity is not None else None,
        total_amount=total_amount,
        currency="USD" if total_amount else None,
        line_items=line_items,
    )
    record.raw_fields = {
        "iv_no": record.iv_no,
        "carton_count": totals["carton_count"] if totals else None,
        "gross_weight": totals["gross_weight"] if totals else None,
        "net_weight": totals["net_weight"] if totals else None,
        "total_quantity": record.total_quantity,
        "total_amount": record.total_amount,
    }
    record.normalized_fields = {
        "iv_no": normalize_identifier(record.iv_no),
        "carton_count": record.carton_count,
        "gross_weight": record.gross_weight,
        "net_weight": record.net_weight,
        "total_quantity": record.total_quantity,
        "total_amount": record.total_amount,
        "consignee": normalize_text(record.consignee),
        "shipper_or_seller": normalize_text(record.shipper_or_seller),
    }
    record.source_evidence = [
        Evidence(source=str(source_path), detail=f"iv_no={record.iv_no}"),
        Evidence(source=str(source_path), detail=f"totals carton={record.carton_count}, gross={record.gross_weight}, net={record.net_weight}, qty={record.total_quantity}, amount={record.total_amount}"),
    ]
    return record


def parse_preentry_classic(text: str, source_path: str | Path) -> SourceRecord:
    lines = [line.strip() for line in text.splitlines()]
    iv_no = _next_value_after_label(lines, "合同协议号")
    consignee = _next_value_after_label(lines, "境外收货人")
    shipper = _first_company_line(lines)
    carton_count = _next_value_after_label(lines, "件数")
    gross_weight = _next_value_after_label(lines, "毛重（千克）") or _next_value_after_label(lines, "毛重(千克)")
    net_weight = _next_value_after_label(lines, "净重（千克）") or _next_value_after_label(lines, "净重(千克)")
    total_match = re.search(r"总价格：([0-9.,]+)USD\s+总数量：([0-9,]+)个", text)
    line_items = _parse_preentry_classic_items(lines)
    total_quantity = normalize_integer(total_match.group(2)) if total_match else _sum_item_quantities(line_items)
    total_amount = normalize_decimal(total_match.group(1)) if total_match else _sum_item_amounts(line_items)

    record = SourceRecord(
        document_type="preentry",
        document_profile="preentry_classic_v1",
        source_path=str(source_path),
        order_numbers=[],
        iv_no=iv_no if iv_no and IV_RE.fullmatch(iv_no) else None,
        consignee=consignee,
        shipper_or_seller=shipper,
        carton_count=normalize_integer(carton_count),
        gross_weight=normalize_decimal(gross_weight),
        net_weight=normalize_decimal(net_weight),
        total_quantity=total_quantity,
        total_amount=total_amount,
        currency="USD" if total_amount else None,
        line_items=line_items,
    )
    record.raw_fields = {
        "iv_no": record.iv_no,
        "carton_count": carton_count,
        "gross_weight": gross_weight,
        "net_weight": net_weight,
        "total_quantity": total_match.group(2) if total_match else total_quantity,
        "total_amount": total_match.group(1) if total_match else total_amount,
    }
    record.normalized_fields = {
        "iv_no": normalize_identifier(record.iv_no),
        "carton_count": record.carton_count,
        "gross_weight": record.gross_weight,
        "net_weight": record.net_weight,
        "total_quantity": record.total_quantity,
        "total_amount": record.total_amount,
        "consignee": normalize_text(record.consignee),
        "shipper_or_seller": normalize_text(record.shipper_or_seller),
    }
    record.source_evidence = [
        Evidence(source=str(source_path), detail=f"iv_no={record.iv_no}"),
        Evidence(source=str(source_path), detail=f"totals carton={record.carton_count}, gross={record.gross_weight}, net={record.net_weight}, qty={record.total_quantity}, amount={record.total_amount}"),
    ]
    return record


def _next_value_after_label(lines: list[str], label: str) -> str | None:
    for index, line in enumerate(lines[:-1]):
        if label in line:
            for value in lines[index + 1 : index + 5]:
                if value:
                    return value
    return None


def _first_company_line(lines: list[str]) -> str | None:
    return next((line for line in lines if "上海锦语澄电子商务有限公司" in line), None)


def _parse_preentry_classic_items(lines: list[str]) -> list[LineItem]:
    item_starts: list[int] = []
    for index, line in enumerate(lines):
        if not re.fullmatch(r"\d{1,3}", line):
            continue
        next_nonempty = _next_nonempty_line(lines, index)
        if next_nonempty and re.match(r"^\d{10}\s+", next_nonempty):
            item_starts.append(index)
    if not item_starts:
        return []

    item_starts.append(len(lines))
    items: list[LineItem] = []
    for item_index in range(len(item_starts) - 1):
        start = item_starts[item_index]
        end = item_starts[item_index + 1]
        block = lines[start:end]
        code_name = next((line for line in block if re.match(r"^\d{10}\s+", line)), None)
        if code_name is None:
            continue
        name_match = re.match(r"^\d{10}\s+(.+)$", code_name)
        if not name_match:
            continue
        name = name_match.group(1).strip()
        weight = _first_matching_value(block, r"^([0-9]+(?:\.[0-9]+)?)千克$")
        quantity = _first_matching_value(block, r"^([0-9,]+)个$")
        unit_price, amount = _extract_classic_item_prices(block)
        items.append(
            LineItem(
                raw_name=name,
                normalized_name=normalize_text(name),
                quantity=normalize_integer(quantity) if quantity else None,
                unit="PCS",
                unit_price=normalize_decimal(unit_price) if unit_price else None,
                amount=normalize_decimal(amount) if amount else None,
                raw_source_ref=f"preentry-classic-item-{len(items) + 1}",
                net_weight=normalize_decimal(weight) if weight else None,
            )
        )
    return items


def _next_nonempty_line(lines: list[str], start: int) -> str | None:
    for line in lines[start + 1 : start + 5]:
        if line:
            return line
    return None


def _first_matching_value(lines: list[str], pattern: str) -> str | None:
    for line in lines:
        match = re.match(pattern, line)
        if match:
            return match.group(1)
    return None


def _extract_classic_item_prices(block: list[str]) -> tuple[str | None, str | None]:
    quantity_index = next((index for index, line in enumerate(block) if re.fullmatch(r"[0-9,]+个", line)), -1)
    candidates: list[str] = []
    for line in block[max(quantity_index + 1, 0) :]:
        if re.fullmatch(r"-", line):
            continue
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", line):
            candidates.append(line)
        if line == "美元":
            break
    unit_price = candidates[0] if candidates else None
    amount = candidates[1] if len(candidates) > 1 else None
    return unit_price, amount


def _sum_item_quantities(line_items: list[LineItem]) -> str | None:
    quantities = [int(item.quantity) for item in line_items if item.quantity is not None]
    if not quantities:
        return None
    return normalize_integer(sum(quantities))


def _sum_item_amounts(line_items: list[LineItem]) -> str | None:
    amounts = [Decimal(item.amount) for item in line_items if item.amount is not None]
    if not amounts:
        return None
    return normalize_decimal(sum(amounts))


def _extract_baiyue_totals(text: str, compact_text: str) -> dict[str, str] | None:
    compact_match = re.search(
        r"成交方式\(3\)([0-9.]+)净重\(千克\)([0-9.]+)毛重\(千克\)([0-9]+)件数",
        compact_text,
    )
    if compact_match:
        return {
            "net_weight": compact_match.group(1),
            "gross_weight": compact_match.group(2),
            "carton_count": compact_match.group(3),
        }

    line_match = re.search(r"纸制或纤维板制盒/箱\s+([0-9]+)\s+([0-9.]+)\s+([0-9.]+)", text)
    if line_match:
        return {
            "carton_count": line_match.group(1),
            "gross_weight": line_match.group(2),
            "net_weight": line_match.group(3),
        }
    return None


def _parse_preentry_baiyue_items(text: str) -> list[LineItem]:
    lines = [line.strip() for line in text.splitlines()]
    item_starts: list[tuple[int, re.Match[str]]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^(\d{1,3})\s+(\d{10})\s*(.*)$", line)
        if match:
            item_starts.append((index, match))
    if not item_starts:
        return []

    leading_text = "\n".join(lines[: item_starts[0][0]])
    leading_item_pairs = list(reversed(re.findall(r"([0-9]+(?:\.[0-9]+)?)千克\s*([0-9]+)个", leading_text)))

    items: list[LineItem] = []
    for index, (start, match) in enumerate(item_starts):
        end = item_starts[index + 1][0] if index + 1 < len(item_starts) else len(lines)
        block = lines[start:end]
        raw_name = _extract_baiyue_item_name(match.group(3), block)
        if raw_name is None:
            continue
        net_weight = _extract_baiyue_item_net_weight(block)
        quantity = _extract_baiyue_item_quantity(block)
        if index < len(leading_item_pairs):
            leading_weight, leading_quantity = leading_item_pairs[index]
            if net_weight is None:
                net_weight = leading_weight
            if quantity is None:
                quantity = leading_quantity
        unit_price, amount = _extract_baiyue_item_prices(block)
        items.append(
            LineItem(
                raw_name=raw_name,
                normalized_name=normalize_text(raw_name),
                quantity=normalize_integer(quantity) if quantity else None,
                unit="PCS",
                unit_price=normalize_decimal(unit_price) if unit_price else None,
                amount=normalize_decimal(amount) if amount else None,
                raw_source_ref=f"preentry-baiyue-item-{index + 1}",
                net_weight=normalize_decimal(net_weight) if net_weight else None,
            )
        )
    return items


def _extract_baiyue_item_name(inline_name: str, block: list[str]) -> str | None:
    inline_name = inline_name.strip()
    if _looks_like_baiyue_product_name(inline_name):
        return inline_name
    marker_index = next(
        (index for index, line in enumerate(block) if line == "(1)" or "照章征税" in line),
        None,
    )
    if marker_index is not None:
        for line in block[marker_index + 1 :]:
            if _looks_like_baiyue_product_name(line):
                return line.strip()
    for line in reversed(block[1:]):
        if _looks_like_baiyue_product_name(line):
            return line.strip()
    return None


def _looks_like_baiyue_product_name(value: str) -> bool:
    value = value.strip()
    if not value:
        return False
    if value in {"中国", "美国", "中国香港"}:
        return False
    if re.search(r"(千克|美元|照章征税|征免|商品|项号|海关|预录入|编号|页码|申报单位|特殊关系|确认|自报自缴|水运中转|报关人员|海关批注|标记唛码|备注|备案号|申报日期|出口日期|出境关别|合同协议号|随附单证|电话)", value):
        return False
    if re.fullmatch(r"[\d.]+(?:个)?", value):
        return False
    if re.fullmatch(r"\([A-Z0-9]+\)", value):
        return False
    if value.startswith("4|"):
        return False
    return bool(re.search(r"[\u4e00-\u9fff]", value))


def _extract_baiyue_item_quantity(block: list[str]) -> str | None:
    for line in block:
        match = re.search(r"([0-9]+)\s*个", line)
        if match:
            return match.group(1)
    return None


def _extract_baiyue_item_net_weight(block: list[str]) -> str | None:
    for line in block:
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*千克", line)
        if match:
            return match.group(1)
    return None


def _extract_baiyue_item_prices(block: list[str]) -> tuple[str | None, str | None]:
    decimals: list[str] = []
    for line in block:
        if "千克" in line or line.startswith("4|"):
            continue
        if re.fullmatch(r"[0-9]+\.\d+", line):
            decimals.append(line)
    unit_price = decimals[0] if decimals else None
    amount = decimals[1] if len(decimals) > 1 else None
    return unit_price, amount



def _parse_customs_invoice_items(text: str) -> list[LineItem]:
    start = text.find("INVOICE")
    end = text.find("SALES CONTRACT")
    section = text[start:end] if start != -1 and end != -1 else text
    items: list[LineItem] = []
    for line in section.splitlines():
        stripped = line.strip()
        match = re.match(r"(.+?)\s+([0-9,]+)\s+\$([0-9.]+)\s+\$([0-9,]+(?:\.[0-9]+)?)$", stripped)
        if not match or stripped.startswith("TOTAL:") or stripped.startswith("TO."):
            continue
        name = match.group(1).strip()
        if name in {"MADE IN CHINA", "Description of Goods"}:
            continue
        packing_item = _find_customs_packing_item(text, name, normalize_integer(match.group(2)))
        items.append(
            LineItem(
                raw_name=name,
                normalized_name=normalize_text(name),
                quantity=normalize_integer(match.group(2)),
                unit="PCS",
                unit_price=normalize_decimal(match.group(3)),
                amount=normalize_decimal(match.group(4)),
                raw_source_ref=f"customs-invoice-{len(items)+1}",
                gross_weight=packing_item.get("gross_weight") if packing_item else None,
                net_weight=packing_item.get("net_weight") if packing_item else None,
            )
        )
    return items


def _find_customs_packing_item(text: str, name: str, quantity: str | None) -> dict[str, str] | None:
    for line in text.splitlines():
        if name not in line:
            continue
        numbers = re.findall(r"[0-9,]+(?:\.[0-9]+)?", line)
        if len(numbers) < 5:
            continue
        item_quantity = normalize_integer(numbers[0])
        if quantity is not None and item_quantity != quantity:
            continue
        return {
            "quantity": item_quantity or numbers[0],
            "carton_count": normalize_integer(numbers[1]) or numbers[1],
            "gross_weight": normalize_decimal(numbers[2]) or numbers[2],
            "net_weight": normalize_decimal(numbers[3]) or numbers[3],
            "measurement": normalize_decimal(numbers[4]) or numbers[4],
        }
    return None
