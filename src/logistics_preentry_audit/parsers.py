from __future__ import annotations

import re
from pathlib import Path

from .models import Evidence, LineItem, SourceRecord
from .normalization import normalize_decimal, normalize_identifier, normalize_integer, normalize_text

ORDER_RE = re.compile(r"BAZUS\d{9}")
IV_RE = re.compile(r"JYC\d{4}-\d-\d{1,2}-\d{2}-\d{2}")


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
            )
        )
    return items



def parse_customs_pdf(text: str, source_path: str | Path) -> SourceRecord:
    lines = text.splitlines()
    iv_match = re.search(r"INV NO\.:\s*([A-Z0-9\-]+)", text)
    packing_totals = re.search(r"TOTAL:\s+([0-9]+)\s+([0-9]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)", text)
    amount_match = re.search(r"TOTAL:\s+([0-9]+)\s+US\$([0-9,]+(?:\.[0-9]+)?)", text)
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
        carton_count=normalize_integer(packing_totals.group(2)) if packing_totals else None,
        gross_weight=normalize_decimal(packing_totals.group(3)) if packing_totals else None,
        net_weight=normalize_decimal(packing_totals.group(4)) if packing_totals else None,
        total_quantity=normalize_integer(packing_totals.group(1)) if packing_totals else None,
        total_amount=normalize_decimal(amount_match.group(2)) if amount_match else None,
        currency="USD" if amount_match else None,
        line_items=line_items,
    )
    record.raw_fields = {
        "iv_no": record.iv_no,
        "carton_count": packing_totals.group(2) if packing_totals else None,
        "gross_weight": packing_totals.group(3) if packing_totals else None,
        "net_weight": packing_totals.group(4) if packing_totals else None,
        "total_quantity": packing_totals.group(1) if packing_totals else None,
        "total_amount": amount_match.group(2) if amount_match else None,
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



def _parse_customs_invoice_items(text: str) -> list[LineItem]:
    start = text.find("INVOICE")
    end = text.find("SALES CONTRACT")
    section = text[start:end] if start != -1 and end != -1 else text
    items: list[LineItem] = []
    for line in section.splitlines():
        stripped = line.strip()
        match = re.match(r"(.+?)\s+([0-9]+)\s+\$([0-9.]+)\s+\$([0-9,]+(?:\.[0-9]+)?)$", stripped)
        if not match or stripped.startswith("TOTAL:") or stripped.startswith("TO."):
            continue
        name = match.group(1).strip()
        if name in {"MADE IN CHINA", "Description of Goods"}:
            continue
        items.append(
            LineItem(
                raw_name=name,
                normalized_name=normalize_text(name),
                quantity=normalize_integer(match.group(2)),
                unit="PCS",
                unit_price=normalize_decimal(match.group(3)),
                amount=normalize_decimal(match.group(4)),
                raw_source_ref=f"customs-invoice-{len(items)+1}",
            )
        )
    return items
