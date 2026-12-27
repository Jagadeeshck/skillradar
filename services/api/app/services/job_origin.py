from __future__ import annotations
LIVE_SOURCES = frozenset({"greenhouse", "lever", "ashby", "smartrecruiters", "workable", "adzuna", "remoteok"})
MOCK_SOURCES = frozenset({"mock_linkedin", "mock_indeed", "global_banks_watchlist"})
IMPORTED_SOURCES = frozenset({"csv_import", "json_import"})
ADZUNA_ATTRIBUTION = {"text": "Jobs by Adzuna", "url": "https://www.adzuna.com"}
REMOTEOK_ATTRIBUTION = {"text": "Jobs via Remote OK", "url": "https://remoteok.com"}
_ATTRIBUTIONS = {"adzuna": ADZUNA_ATTRIBUTION, "remoteok": REMOTEOK_ATTRIBUTION}
def data_origin(source: str | None) -> str:
    name = (source or "").strip().lower()
    if name in LIVE_SOURCES:
        return "live"
    if name in MOCK_SOURCES:
        return "mock"
    if name in IMPORTED_SOURCES:
        return "imported"
    return "demo"
def source_attribution(source: str | None) -> dict[str, str] | None:
    attribution = _ATTRIBUTIONS.get((source or "").strip().lower())
    return dict(attribution) if attribution else None
