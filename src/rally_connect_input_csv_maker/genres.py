from __future__ import annotations

from typing import Any


MGX_CATEGORY_GENRES = (
    "Action",
    "Adventure",
    "Animation",
    "Christmas",
    "Classic",
    "Comedy",
    "Cooking",
    "Country",
    "Documentary",
    "Drama",
    "Educational",
    "Faith",
    "Family",
    "Family2",
    "Home",
    "For Kids",
    "Lifestyle",
    "Ministry",
    "Music",
    "Mystery",
    "Patriotic",
    "Remodel",
    "Romance",
    "Romantic Comedy",
    "About Sports",
    "For Teens",
    "Thriller",
    "Traditional",
    "Western",
)

MGX_CATEGORY_GENRE_BY_CASEFOLD = {genre.casefold(): genre for genre in MGX_CATEGORY_GENRES}
GENRE_MAIN_OVERRIDES = {
    "animation": "For Kids",
    "kids": "For Kids",
}


def canonical_mgx_genre(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return MGX_CATEGORY_GENRE_BY_CASEFOLD.get(text.casefold())


def normalize_genre_main(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    override = GENRE_MAIN_OVERRIDES.get(text.casefold())
    if override:
        return override
    return canonical_mgx_genre(text) or text


def prioritize_mgx_category_parts(parts: list[str]) -> list[str]:
    if not parts:
        return []

    for_kids_index = next(
        (index for index, part in enumerate(parts) if part.strip().casefold() == "for kids"),
        None,
    )
    if for_kids_index is not None:
        selected_index = for_kids_index
    else:
        selected_index = next(
            (index for index, part in enumerate(parts) if canonical_mgx_genre(part) is not None),
            0,
        )

    selected = parts[selected_index]
    canonical = canonical_mgx_genre(selected)
    reordered = [canonical or selected]
    reordered.extend(part for index, part in enumerate(parts) if index != selected_index)
    return reordered

