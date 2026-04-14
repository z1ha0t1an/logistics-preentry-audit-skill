from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .models import Evidence, SourceRecord
from .normalization import normalize_identifier, normalize_integer


@dataclass
class ExcelMatch:
    row_index: int
    order_number: str
    iv_no: str
    total_ctns: Any
    warehouse: Any
    row_values: dict[str, Any]


class ExcelResolver:
    def __init__(self, excel_path: str | Path, sheet_name: str = "报关信息") -> None:
        self.excel_path = Path(excel_path)
        self.sheet_name = sheet_name
        self._index: dict[str, list[ExcelMatch]] = {}
        self._iv_index: dict[str, list[ExcelMatch]] = {}
        self._loaded = False

    def load(self) -> None:
        if self._loaded:
            return
        workbook = load_workbook(self.excel_path, read_only=True, data_only=True)
        worksheet = workbook[self.sheet_name]
        headers = [cell for cell in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        for row_index, row in enumerate(worksheet.iter_rows(min_row=2, values_only=True), start=2):
            values = dict(zip(headers, row))
            order_number = values.get("订单号")
            iv_no = values.get("IV  NO") or values.get("IV NO")
            if not order_number or not iv_no:
                continue
            normalized_order = normalize_identifier(str(order_number))
            match = ExcelMatch(
                row_index=row_index,
                order_number=str(order_number),
                iv_no=str(iv_no),
                total_ctns=values.get("总箱数"),
                warehouse=values.get("FBA仓库代码"),
                row_values=values,
            )
            self._index.setdefault(normalized_order, []).append(match)
            self._iv_index.setdefault(str(iv_no), []).append(match)
        self._loaded = True

    def resolve_orders(self, order_numbers: list[str]) -> list[ExcelMatch]:
        self.load()
        found: list[ExcelMatch] = []
        seen: set[tuple[int, str]] = set()
        for order in order_numbers:
            normalized_order = normalize_identifier(order)
            for match in self._index.get(normalized_order, []):
                key = (match.row_index, match.order_number)
                if key not in seen:
                    seen.add(key)
                    found.append(match)
        return found

    def resolve_iv_group(self, iv_no: str) -> list[ExcelMatch]:
        self.load()
        return list(self._iv_index.get(iv_no, []))

    def build_record(self, matches: list[ExcelMatch]) -> SourceRecord:
        iv_no = matches[0].iv_no if matches else None
        total_ctns = sum(int(match.total_ctns) for match in matches if match.total_ctns is not None)
        record = SourceRecord(
            document_type="excel",
            document_profile="excel_baoguan_v1",
            source_path=str(self.excel_path),
            order_numbers=[match.order_number for match in matches],
            iv_no=iv_no,
            carton_count=normalize_integer(total_ctns) if matches else None,
        )
        record.raw_fields = {
            "rows": [match.row_values for match in matches],
            "iv_no": iv_no,
            "carton_count": total_ctns if matches else None,
        }
        record.normalized_fields = {
            "iv_no": normalize_identifier(iv_no),
            "carton_count": record.carton_count,
        }
        record.source_evidence = [
            Evidence(source=str(self.excel_path), detail=f"row {match.row_index}: order={match.order_number}, iv_no={match.iv_no}, total_ctns={match.total_ctns}")
            for match in matches
        ]
        return record
