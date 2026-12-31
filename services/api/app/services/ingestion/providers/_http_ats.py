from __future__ import annotations

import re
from typing import Any

from app.services.ingestion.http import IngestionHttpError, get_json
from app.services.ingestion.providers.base import NormalizedJobPosting, ProviderMode, RawJobPosting, SourceFetchResult
from app.services.ingestion.providers.csv_import import StructuredListProvider

BOARD_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
ATS_KEY = "__ats__"
HTTP_MODES = {ProviderMode.public_ats_feed, ProviderMode.direct_public_api}


def board_id_from_config(config: dict[str, Any]) -> str:
    value = str(config.get("board_id") or config.get("board_token") or config.get("company") or config.get("company_slug") or "").strip()
    if not BOARD_ID_RE.match(value):
        raise ValueError("config.board_id is missing or has invalid characters")
    return value


class HttpAtsProvider(StructuredListProvider):
    """Public ATS job board provider. Structured csv/json use of the same provider name keeps working."""

    default_mode = ProviderMode.public_ats_feed
    supported_modes = {ProviderMode.public_ats_feed, ProviderMode.direct_public_api, ProviderMode.approved_feed, ProviderMode.user_uploaded_csv, ProviderMode.user_uploaded_json, ProviderMode.mock}

    # fetch_items sets this to False when it could not list the whole board (cap hit, pagination stopped early).
    fetch_complete: bool = True
    def fetch_items(self, board_id: str, config: dict[str, Any]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def normalise_item(self, source: str, mode: ProviderMode, company_name: str, item: dict[str, Any]) -> NormalizedJobPosting | None:
        raise NotImplementedError

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        requested = config.get("mode")
        if requested and ProviderMode(str(requested)) not in HTTP_MODES:
            return super().fetch(config)
        if not requested and config.get("jobs"):
            return super().fetch(config)
        mode = self._mode(config, self.default_mode)
        board_id = board_id_from_config(config)
        company_name = str(config.get("company_name") or board_id).strip()
        self.fetch_complete = True
        try:
            items = self.fetch_items(board_id, config)
        except IngestionHttpError as exc:
            raise RuntimeError(f"Could not fetch {self.provider_name} board: {exc}") from None
        payload = [{ATS_KEY: {"company_name": company_name}, "item": item} for item in items if isinstance(item, dict)]
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=payload, jobs_found=len(payload), metadata={"complete": self.fetch_complete})

    def normalise(self, raw_jobs: list[RawJobPosting]) -> list[NormalizedJobPosting]:
        jobs: list[NormalizedJobPosting] = []
        structured: list[RawJobPosting] = []
        for raw_job in raw_jobs:
            meta = raw_job.raw.get(ATS_KEY)
            if not isinstance(meta, dict):
                structured.append(raw_job)
                continue
            posting = self.normalise_item(raw_job.source, raw_job.mode, str(meta.get("company_name") or ""), raw_job.raw.get("item") or {})
            if posting is not None:
                jobs.append(posting)
        if structured:
            jobs.extend(super().normalise(structured))
        return jobs


def get_list(url: str, params: dict[str, Any] | None, key: str | None) -> list[dict[str, Any]]:
    payload = get_json(url, params=params)
    items = payload.get(key) if key and isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise RuntimeError("Response did not contain the expected list")
    return [item for item in items if isinstance(item, dict)]
