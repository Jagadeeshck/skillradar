from __future__ import annotations

import json
from typing import Any

from app.services.ingestion.providers.base import ProviderMode, SourceFetchResult
from app.services.ingestion.providers.csv_import import StructuredListProvider


class JsonImportProvider(StructuredListProvider):
    provider_name = "json_import"
    supported_modes = {ProviderMode.user_uploaded_json, ProviderMode.manual_export, ProviderMode.approved_feed}

    def fetch(self, config: dict[str, Any]) -> SourceFetchResult:
        mode = self._mode(config, ProviderMode.user_uploaded_json)
        payload = config.get("jobs")
        if payload is None and config.get("json"):
            payload = json.loads(str(config["json"]))
        rows = payload if isinstance(payload, list) else []
        return SourceFetchResult(source=str(config.get("source") or self.provider_name), provider=self.provider_name, mode=mode, payload=rows, jobs_found=len(rows))
