from __future__ import annotations

from importlib.resources import files
from pathlib import Path

TEMPLATE_SHEET = "Template"
HEADER_ROW = 1
DATA_START_ROW = 3
TEMPLATE_FILENAME = "rally_connect_input_template.xlsx"
ICON_FILENAME = "rally_connect_input_csv_maker_icon.png"

EXCLUDED_OUTPUT_FIELDS = {
    "rightsDRMrequired",
}

REQUIRED_FIELDS = [
    "assetNameSDVI",
    "assetVodStartDate",
    "assetVodEndDate",
    "contentType",
    "titleVod",
    "genreMain",
    "director1",
    "rightsLicenseType",
    "rightsTerritory",
]

ENDPOINT_FIELDS = {
    "endpoint_Amazon",
    "endpoint_Roku",
    "endpoint_Frndly",
    "endpoint_YouTube",
    "endpoint_DirectTV",
    "endpoint_Truth",
}

DEFAULT_VALUES = {
    "Grandfathered": True,
    "rightsAllowDownload": False,
    "rightsLicenseRightsDescription": "SWP",
    "rightsLicenseType": "SVOD",
    "rightsPricingTier": "Category",
    "rightsTerritory": "US",
}

FIELD_ALIASES = {
    "assetNameSDVI": [
        "asset name sdvi",
        "asset name",
        "sdvi asset",
        "external reference",
        "internal asset name",
        "title internal alias",
        "episode title internal alias",
        "series title internal alias",
    ],
    "Grandfathered": ["grandfathered", "is grandfathered"],
    "SourceMedia": [
        "source media",
        "source path",
        "source",
        "s3 path",
        "s3 feature path",
        "media path",
        "feature path",
        "source url",
    ],
    "assetVodStartDate": [
        "asset vod start date",
        "tvod start date",
        "start",
        "start date",
        "window start",
        "rights start",
        "license start",
    ],
    "assetVodEndDate": [
        "asset vod end date",
        "tvod end date",
        "end",
        "end date",
        "window end",
        "fixed end date",
        "rights end",
        "license end",
    ],
    "contentType": ["content type", "content type", "work type", "worktype", "asset type", "type"],
    "titleVod": [
        "title vod",
        "title",
        "whats on title",
        "program title",
        "movie title",
        "episode title display unlimited",
        "episode title internal alias",
        "episode title",
    ],
    "titleSeries": [
        "title series",
        "series title",
        "series name",
        "parent series",
        "series title display unlimited",
        "series title internal alias",
    ],
    "titleEpisode": [
        "title episode",
        "episode title",
        "episode name",
        "episode title display",
        "episode title display unlimited",
        "episode title internal alias",
    ],
    "seasonNumber": ["season number", "season", "seasonnumber"],
    "episodeAirOrder": [
        "episode air order",
        "episode number",
        "episode #",
        "product code",
        "episode",
        "distribution number",
        "episodenumber",
    ],
    "IdGUID": ["id guid", "guid", "global id", "uuid", "mpx guid"],
    "idSku": ["id sku", "vod id sku", "newsku", "new sku"],
    "idSku_CVP": ["id sku cvp", "vod id sku cvp", "cvp sku", "content id"],
    "vodSeriesId (SKU)": ["series newsku", "series new sku", "parentseriesmediaid"],
    "vodSeriesId (SKU)_CVP": ["vod series id cvp", "series cvp sku", "series content id", "cvp series id"],
    "vodSeasonId (SKU)": ["season newsku", "season new sku"],
    "vodSeasonId (SKU)_CVP": ["vod season id cvp", "season cvp sku", "season content id", "cvp season id"],
    "idTMS": ["id tms", "tms id", "tmsnumber", "tms number"],
    "idTMS_series": ["id tms series", "series tms id"],
    "descriptionLong": [
        "description long",
        "long description",
        "long description printed press",
        "listing description",
        "description",
        "synopsis",
    ],
    "descriptionMedium": ["description medium", "medium description", "listing description", "description"],
    "descriptionShort": ["description short", "listing description", "short synopsis"],
    "descriptionSeason": ["description season", "season description", "short description", "additional description 2"],
    "descriptionSeries": ["description series", "series description", "short description"],
    "studio": [
        "studio",
        "recording studio",
        "company display credit",
        "company",
        "production company",
        "production company (single)",
    ],
    "productionCompany": ["production company", "productioncompany", "production company (single)"],
    "countryOrigin": ["country origin", "country of origin", "origin country", "production regions"],
    "actorName1": ["actor name 1", "actor 1", "cast 1", "principal cast 1"],
    "actorName2": ["actor name 2", "actor 2", "cast 2", "principal cast 2"],
    "actorName3": ["actor name 3", "actor 3", "cast 3", "principal cast 3"],
    "actorName4": ["actor name 4", "actor 4", "cast 4", "principal cast 4"],
    "director1": ["director 1", "director", "directors"],
    "director2": ["director 2"],
    "producer1": ["producer 1", "producer1", "producer", "producers"],
    "producer2": ["producer 2", "producer2"],
    "writer1": ["writer 1", "writer"],
    "writer2": ["writer 2"],
    "genreMain": ["genre main", "main genre", "genre", "category", "on-demand content categories"],
    "genreSub1": ["genre sub 1", "subgenre 1", "genre 2"],
    "genreSub2": ["genre sub 2", "subgenre 2", "genre 3"],
    "productionYear": ["production year", "release year", "releaseyear"],
    "premiereDate": [
        "premiere date",
        "date 1",
        "date1",
        "pubdate",
        "pub date",
        "release history original",
        "original release date",
    ],
    "premiereYear": ["premiere year"],
    "Series_Release_Date": ["series release date", "series_release_date"],
    "ratingCSA": ["rating csa", "csa rating"],
    "ratingCSAAdvisory": ["rating csa advisory", "csa advisory"],
    "ratingMPA": ["rating mpa", "rating mpaa", "mpa rating", "mpaa rating"],
    "ratingMPAAdvisory": ["rating mpa advisory", "rating mpaa advisory", "mpa advisory"],
    "ratingTV": [
        "rating tv",
        "tv rating",
        "parental rating",
        "parental rating and regulator",
        "parental rating and regulator default regulator",
        "parental rating and regulator (default regulator)",
    ],
    "ratingTVAdvisory": ["rating tv advisory", "tv advisory", "rating reason"],
    "language": ["language", "language 1", "asset language", "assetlanguage"],
    "languageSubtitle": ["language subtitle", "language 1", "subtitle language", "subtitling language", "caption language"],
    "rightsAllowDownload": ["rights allow download", "download"],
    "rightsDRMrequired": ["rights drm required", "drm required", "drm"],
    "rightsLicenseRightsDescription": [
        "rights license rights description",
        "license rights description",
        "rights description",
        "all streaming rights",
    ],
    "rightsLicenseType": ["rights license type", "license type", "licensetype"],
    "rightsPricingTier": ["rights pricing tier", "price type", "pricing tier"],
    "rightsTerritory": ["rights territory", "territory"],
    "idParentRef": ["id parent ref", "parent ref", "parent id"],
    "mediaExpectedFormat": ["media expected format", "format profile"],
    "mediaHouseNumber": ["media house number", "house number"],
    "runtime": ["runtime", "total runtime", "totalruntime", "duration", "duration 1", "product duration"],
    "idMedia (MediaGenix)": ["id media", "media id", "mediagenix media id", "mpx media id", "cvp media id", "cvpmediaid"],
    "idProduct (MediaGenix)": [
        "id product",
        "program id",
        "mediagenix product id",
        "mpx program id",
        "cvp program id",
        "cvpprogramid",
    ],
    "titleKeywords": ["title keywords", "keywords", "key words", "category", "on-demand content categories"],
    "titleSchedule": ["title schedule", "schedule title"],
    "vodMediaId (SKU)": ["vod media id", "media sku"],
    "vodProgramId (SKU)": ["vod program id", "program sku"],
}


def bundled_template_path() -> Path:
    return Path(files("rally_connect_input_csv_maker").joinpath("templates", TEMPLATE_FILENAME))


def bundled_icon_path() -> Path:
    return Path(files("rally_connect_input_csv_maker").joinpath("assets", ICON_FILENAME))
