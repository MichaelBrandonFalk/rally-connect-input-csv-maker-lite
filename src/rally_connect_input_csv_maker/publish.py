from __future__ import annotations

from typing import Any

from .mapper import TargetField

PUBLISH_TYPES = (
    "Full Delivery",
    "Full package replacement",
    "Full Delete",
    "Metadata Update",
)

ENDPOINT_OPTIONS = (
    ("Amazon", "endpoint_Amazon"),
    ("Roku", "endpoint_Roku"),
    ("Frndly", "endpoint_Frndly"),
    ("DirectTV", "endpoint_DirectTV"),
    ("YouTube", "endpoint_YouTube"),
    ("Truth", "endpoint_Truth"),
)

ALL_ENDPOINT_HEADERS = tuple(header for _, header in ENDPOINT_OPTIONS)
TRUTH_ENDPOINT_HEADER = "endpoint_Truth"


def apply_publish_endpoints(
    rows: list[dict[str, Any]],
    fields: list[TargetField],
    publish_type: str,
    selected_endpoints: set[str] | list[str] | tuple[str, ...],
) -> int:
    selected = set(selected_endpoints)
    value = publish_type if publish_type in PUBLISH_TYPES else PUBLISH_TYPES[0]
    endpoint_fields = {
        field.header: field
        for field in fields
        if field.occurrence == 1 and field.header in ALL_ENDPOINT_HEADERS
    }

    populated = 0
    for row in rows:
        for header in ALL_ENDPOINT_HEADERS:
            field = endpoint_fields.get(header)
            if not field:
                continue
            row[field.key] = value if header in selected else None
            if header in selected:
                populated += 1
    return populated
