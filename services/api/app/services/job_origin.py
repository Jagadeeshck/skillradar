from __future__ import annotations
LIVE_SOURCES = frozenset({"greenhouse", "lever", "ashby", "smartrecruiters", "workable", "adzuna", "remoteok"})
MOCK_SOURCES = frozenset({"mock_linkedin", "mock_indeed", "global_banks_watchlist"})
IMPORTED_SOURCES = frozenset({"csv_import", "json_import"})
ADZUNA_ATTRIBUTION = {"text": "Jobs by Adzuna", "url": "https://www.adzuna.com"}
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
    return dict(ADZUNA_ATTRIBUTION) if (source or "").strip().lower() == "adzuna" else None
