from __future__ import annotations

from app.services.ingestion.providers.base import ProviderMode, SourceFetchResult
from app.services.ingestion.providers.csv_import import StructuredListProvider

GLOBAL_BANK_WATCHLIST = [
    {"name": "JPMorgan Chase", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://careers.jpmorgan.com/"},
    {"name": "Bank of America", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://careers.bankofamerica.com/"},
    {"name": "Citigroup", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://jobs.citi.com/"},
    {"name": "Goldman Sachs", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://www.goldmansachs.com/careers/"},
    {"name": "Morgan Stanley", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://www.morganstanley.com/people-opportunities/"},
    {"name": "HSBC", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://www.hsbc.com/careers/"},
    {"name": "Barclays", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://search.jobs.barclays/"},
    {"name": "Deutsche Bank", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://careers.db.com/"},
    {"name": "UBS", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://www.ubs.com/global/en/careers.html"},
    {"name": "BNP Paribas", "country_scope": "global", "provider": "company_career", "mode": "company_career_page", "base_url": "https://group.bnpparibas/en/careers"},
]


class GlobalBanksWatchlistProvider(StructuredListProvider):
    provider_name = "global_banks_watchlist"
    supported_modes = {ProviderMode.mock, ProviderMode.approved_feed}

    def fetch(self, config):
        mode = self._mode(config, ProviderMode.mock)
        jobs = []
        for idx, bank in enumerate(GLOBAL_BANK_WATCHLIST[: int(config.get("limit") or 5)], start=1):
            jobs.append({
                "id": f"global-bank-poc-{idx}",
                "company_name": bank["name"],
                "title": "POC Technology Platform Engineer",
                "description": "POC watchlist seed job requiring Python, Kubernetes, AWS, SQL and observability skills.",
                "city": "Global",
                "country": bank["country_scope"],
                "remote_policy": "varies_by_country",
                "apply_url": bank["base_url"],
            })
        return SourceFetchResult(source="global_banks_watchlist", provider=self.provider_name, mode=mode, payload=jobs, jobs_found=len(jobs), metadata={"watchlist_count": len(GLOBAL_BANK_WATCHLIST), "compliance_status": "mock_only"})


def source_seed_rows() -> list[dict[str, str | bool]]:
    return [
        {**bank, "enabled": False, "global_scope": True, "compliance_status": "needs_review", "notes": "POC watchlist only; validate provider terms before enabling."}
        for bank in GLOBAL_BANK_WATCHLIST
    ]
