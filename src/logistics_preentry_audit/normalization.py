from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional


WHITESPACE_RE = re.compile(r"\s+")
PUNCT_TRANSLATION = str.maketrans({
    "，": ",",
    "。": ".",
    "：": ":",
    "；": ";",
    "（": "(",
    "）": ")",
    "【": "[",
    "】": "]",
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "－": "-",
    "—": "-",
    "–": "-",
})


def normalize_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = value.translate(PUNCT_TRANSLATION).strip()
    text = WHITESPACE_RE.sub(" ", text)
    return text.casefold()



def normalize_identifier(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = normalize_text(value)
    if text is None:
        return None
    return text.replace(" ", "")



def normalize_decimal(value: Optional[str | int | float | Decimal]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, Decimal):
        number = value
    else:
        text = str(value).strip()
        if not text:
            return None
        text = text.replace("$", "").replace("USD", "").replace(",", "")
        text = WHITESPACE_RE.sub("", text)
        try:
            number = Decimal(text)
        except InvalidOperation:
            return None
    normalized = number.quantize(Decimal("0.01")) if number != number.to_integral() else number.quantize(Decimal("1"))
    normalized_str = format(normalized, "f")
    if "." in normalized_str:
        normalized_str = normalized_str.rstrip("0").rstrip(".")
    return normalized_str



def normalize_integer(value: Optional[str | int | float]) -> Optional[str]:
    normalized = normalize_decimal(value)
    if normalized is None:
        return None
    try:
        return str(int(Decimal(normalized)))
    except InvalidOperation:
        return normalized
