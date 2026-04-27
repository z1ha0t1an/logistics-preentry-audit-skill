from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .models import SourceRecord
from .parsers import IV_RE, ORDER_RE, extract_order_numbers, parse_customs_pdf, parse_preentry, parse_preentry_baiyue, parse_preentry_classic
from .pdf_text import PdfTextError, extract_text, extract_text_default


CUSTOMS_FILENAME_MARKER = "报关资料&申报要素"
PREENTRY_DECLARATION_MARKER = "中华人民共和国海关出口货物报关单"


class DocumentExtractionError(RuntimeError):
    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


@dataclass(frozen=True)
class ExtractorSelection:
    document_type: str
    profile: str
    score: int
    reason: str


class DocumentExtractor(Protocol):
    document_type: str
    profile: str

    def match(self, source_path: str | Path) -> ExtractorSelection | None: ...

    def extract(self, source_path: str | Path) -> SourceRecord: ...


def looks_like_customs_dossier_filename(source_path: str | Path) -> bool:
    return CUSTOMS_FILENAME_MARKER in Path(source_path).name


def looks_like_bazus_preentry_filename(source_path: str | Path) -> bool:
    return bool(ORDER_RE.search(Path(source_path).name))


def looks_like_baiyue_preentry_filename(source_path: str | Path) -> bool:
    name = Path(source_path).name
    if "附加页" in name:
        return False
    return "报关" in name and not looks_like_customs_dossier_filename(source_path) and bool(IV_RE.search(name))


def looks_like_preentry_text(text: str) -> bool:
    compact_text = re.sub(r"\s+", "", text)
    return (
        PREENTRY_DECLARATION_MARKER in text
        and "合同协议号" in compact_text
    )


def _looks_like_bazus_preentry_text(text: str) -> bool:
    return bool(
        ORDER_RE.search(text)
        or re.search(r"^\s*\d+[ \t]+\d{10}.+?[ \t]+[0-9.]+\s*千克[ \t]+[0-9.]+", text, re.MULTILINE)
    )


def _looks_like_baiyue_preentry_text(text: str) -> bool:
    if not re.search(r"^\s*\d{1,3}[ \t]+\d{10}\s*", text, re.MULTILINE):
        return False
    return bool(
        re.search(r"^\s*[0-9]+(?:\.[0-9]+)?千克\s*$", text, re.MULTILINE)
        or "成交数量合计" in text
        or "总金额：美元" in text
    )


def _looks_like_classic_preentry_text(text: str) -> bool:
    compact_text = re.sub(r"\s+", "", text)
    has_classic_header = (
        "商品名称、规格型号数量及单位单价/总价/币制" in compact_text
        or "商品名称及规格型号数量及单位单价/总价/币制" in compact_text
    )
    return bool(
        has_classic_header
        and re.search(r"(?m)^\s*1\s*$[\s\S]{0,120}^\s*\d{10}\s+", text)
    )


def _extract_probe_text(source_path: str | Path) -> str:
    try:
        return extract_text_default(source_path)
    except PdfTextError:
        return extract_text(source_path)


def _select_preentry_by_text(source_path: str | Path) -> ExtractorSelection | None:
    if looks_like_customs_dossier_filename(source_path):
        return None
    try:
        text = _extract_probe_text(source_path)
    except PdfTextError:
        return None
    if not looks_like_preentry_text(text):
        return None
    if _looks_like_bazus_preentry_text(text):
        return ExtractorSelection(
            document_type="preentry",
            profile="preentry_bazus_v1",
            score=80,
            reason="PDF text matched BAZUS-style pre-entry declaration layout",
        )
    if _looks_like_classic_preentry_text(text):
        return ExtractorSelection(
            document_type="preentry",
            profile="preentry_classic_v1",
            score=70,
            reason="PDF text matched classic pre-entry declaration layout",
        )
    if _looks_like_baiyue_preentry_text(text):
        return ExtractorSelection(
            document_type="preentry",
            profile="preentry_baiyue_v1",
            score=75,
            reason="PDF text matched Baiyue-style pre-entry declaration layout",
        )
    return ExtractorSelection(
        document_type="preentry",
        profile="preentry_unsupported_v1",
        score=10,
        reason="PDF text is a pre-entry declaration, but no supported line-item profile matched",
    )


@dataclass(frozen=True)
class PreentryBazusExtractor:
    document_type: str = "preentry"
    profile: str = "preentry_bazus_v1"

    def match(self, source_path: str | Path) -> ExtractorSelection | None:
        if looks_like_customs_dossier_filename(source_path):
            return None
        if not looks_like_bazus_preentry_filename(source_path):
            return None
        return ExtractorSelection(
            document_type=self.document_type,
            profile=self.profile,
            score=100,
            reason="filename matched BAZUS pre-entry pattern",
        )

    def extract(self, source_path: str | Path) -> SourceRecord:
        try:
            text = extract_text(source_path)
        except PdfTextError as exc:
            raise DocumentExtractionError("pypdf_extract_failed", str(exc)) from exc
        record = parse_preentry(text, source_path, extract_order_numbers(source_path, text))
        record.document_profile = self.profile
        return record


@dataclass(frozen=True)
class PreentryBaiyueExtractor:
    document_type: str = "preentry"
    profile: str = "preentry_baiyue_v1"

    def match(self, source_path: str | Path) -> ExtractorSelection | None:
        if not looks_like_baiyue_preentry_filename(source_path):
            return None
        return ExtractorSelection(
            document_type=self.document_type,
            profile=self.profile,
            score=95,
            reason="filename matched BAIYUE pre-entry pattern",
        )

    def extract(self, source_path: str | Path) -> SourceRecord:
        try:
            text = extract_text_default(source_path)
        except PdfTextError as exc:
            raise DocumentExtractionError("pypdf_default_extract_failed", str(exc)) from exc
        record = parse_preentry_baiyue(text, source_path)
        record.document_profile = self.profile
        return record


@dataclass(frozen=True)
class PreentryClassicExtractor:
    document_type: str = "preentry"
    profile: str = "preentry_classic_v1"

    def match(self, source_path: str | Path) -> ExtractorSelection | None:
        return None

    def extract(self, source_path: str | Path) -> SourceRecord:
        try:
            text = extract_text_default(source_path)
        except PdfTextError as exc:
            raise DocumentExtractionError("pypdf_default_extract_failed", str(exc)) from exc
        record = parse_preentry_classic(text, source_path)
        record.document_profile = self.profile
        return record


@dataclass(frozen=True)
class UnsupportedPreentryExtractor:
    document_type: str = "preentry"
    profile: str = "preentry_unsupported_v1"

    def match(self, source_path: str | Path) -> ExtractorSelection | None:
        return None

    def extract(self, source_path: str | Path) -> SourceRecord:
        raise DocumentExtractionError(
            "preentry_profile_not_supported",
            f"{Path(source_path).name} is a pre-entry declaration, but its line-item layout is not supported yet.",
        )


@dataclass(frozen=True)
class CustomsDossierExtractor:
    document_type: str = "customs_pdf"
    profile: str = "customs_dossier_v1"

    def match(self, source_path: str | Path) -> ExtractorSelection | None:
        if not looks_like_customs_dossier_filename(source_path):
            return None
        return ExtractorSelection(
            document_type=self.document_type,
            profile=self.profile,
            score=100,
            reason=f"filename contains {CUSTOMS_FILENAME_MARKER}",
        )

    def extract(self, source_path: str | Path) -> SourceRecord:
        try:
            text = extract_text(source_path)
        except PdfTextError as exc:
            raise DocumentExtractionError("customs_pdf_extract_failed", str(exc)) from exc
        record = parse_customs_pdf(text, source_path)
        record.document_profile = self.profile
        return record


EXTRACTORS: tuple[DocumentExtractor, ...] = (
    CustomsDossierExtractor(),
    PreentryBazusExtractor(),
    PreentryBaiyueExtractor(),
    PreentryClassicExtractor(),
    UnsupportedPreentryExtractor(),
)


def select_extractor(source_path: str | Path, expected_type: str | None = None) -> ExtractorSelection:
    if expected_type in {None, "preentry"} and not looks_like_customs_dossier_filename(source_path):
        text_match = _select_preentry_by_text(source_path)
        if text_match is not None:
            return text_match

    matches: list[ExtractorSelection] = []
    for extractor in EXTRACTORS:
        if expected_type and extractor.document_type != expected_type:
            continue
        match = extractor.match(source_path)
        if match is not None:
            matches.append(match)
    if not matches:
        requested = expected_type or "any supported document type"
        raise DocumentExtractionError(
            "document_extractor_not_found",
            f"No extractor matched {Path(source_path).name} for {requested}.",
        )
    return sorted(matches, key=lambda item: item.score, reverse=True)[0]


def extract_document(source_path: str | Path, expected_type: str | None = None) -> tuple[SourceRecord, ExtractorSelection]:
    selection = select_extractor(source_path, expected_type=expected_type)
    extractor = next(
        item
        for item in EXTRACTORS
        if item.document_type == selection.document_type and item.profile == selection.profile
    )
    return extractor.extract(source_path), selection
