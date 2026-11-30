from __future__ import annotations

import re
from typing import Any

CVP_SKU_HEADERS = {
    "idSku_CVP",
    "vodSeriesId (SKU)_CVP",
    "vodSeasonId (SKU)_CVP",
}

NON_CVP_SKU_HEADERS = {
    "idSku",
    "vodSeriesId (SKU)",
    "vodSeasonId (SKU)",
}

ALLOWED_SKU_SOURCE_ALIASES = {
    "idSku": {"idsku", "newsku", "newsku2", "vodidsku"},
    "vodSeriesId (SKU)": {"parentseriesmediaid", "seriesnewsku"},
    "vodSeasonId (SKU)": {"seasonnewsku"},
    "idSku_CVP": {"idskucvp", "contentid", "cvpsku", "vodidskucvp"},
    "vodSeriesId (SKU)_CVP": {
        "vodseriesidskucvp",
        "seriescontentid",
        "seriescvpsku",
        "cvpseriesid",
    },
    "vodSeasonId (SKU)_CVP": {
        "vodseasonidskucvp",
        "seasoncontentid",
        "seasoncvpsku",
        "cvpseasonid",
    },
}

CVP_SKU_PATTERN = re.compile(r"^(M_\d+_\d+|S\d+_E\d+_\d+_\d+|S_\d+_\d+|S\d+_\d+_\d+)$")
UUID_PATTERN = re.compile(
    r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"
)
MEDIA_ID_PATTERN = re.compile(r"^\d+$")


def format_sku_value(header: str, value: Any) -> str | None:
    if value is None:
        return None
    text = _stringify(value)
    if not text:
        return None
    if header in CVP_SKU_HEADERS:
        return text if CVP_SKU_PATTERN.fullmatch(text) else None
    if header in NON_CVP_SKU_HEADERS:
        return text if UUID_PATTERN.fullmatch(text) or MEDIA_ID_PATTERN.fullmatch(text) else None
    return text


def is_sku_header(header: str) -> bool:
    return header in CVP_SKU_HEADERS or header in NON_CVP_SKU_HEADERS


def is_allowed_sku_source_alias(header: str, alias: str) -> bool:
    if not is_sku_header(header):
        return True
    normalized_alias = _normalize_alias(alias)
    if "retailer" in normalized_alias or normalized_alias in {"idtms", "idtmsseries"}:
        return False
    return normalized_alias in ALLOWED_SKU_SOURCE_ALIASES.get(header, set())


def _stringify(value: Any) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0+", text):
        return str(int(float(text)))
    return text


def _normalize_alias(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())
