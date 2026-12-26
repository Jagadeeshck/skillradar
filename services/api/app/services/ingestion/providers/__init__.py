from app.services.ingestion.providers.adzuna import AdzunaProvider
from app.services.ingestion.providers.ashby import AshbyProvider
from app.services.ingestion.providers.base import JobSourceProvider, NormalizedJobPosting, ProviderMode, RawJobPosting, SourceFetchResult
from app.services.ingestion.providers.company_career import CompanyCareerProvider
from app.services.ingestion.providers.csv_import import CsvImportProvider
from app.services.ingestion.providers.global_banks_watchlist import GlobalBanksWatchlistProvider
from app.services.ingestion.providers.greenhouse import GreenhouseProvider
from app.services.ingestion.providers.json_import import JsonImportProvider
from app.services.ingestion.providers.lever import LeverProvider
from app.services.ingestion.providers.mock_indeed import MockIndeedProvider
from app.services.ingestion.providers.mock_linkedin import MockLinkedInProvider
from app.services.ingestion.providers.smartrecruiters import SmartRecruitersProvider
from app.services.ingestion.providers.workable import WorkableProvider

PROVIDER_REGISTRY = {
    "greenhouse": GreenhouseProvider,
    "lever": LeverProvider,
    "ashby": AshbyProvider,
    "smartrecruiters": SmartRecruitersProvider,
    "workable": WorkableProvider,
    "adzuna": AdzunaProvider,
    "company_career": CompanyCareerProvider,
    "csv_import": CsvImportProvider,
    "json_import": JsonImportProvider,
    "mock_linkedin": MockLinkedInProvider,
    "mock_indeed": MockIndeedProvider,
    "global_banks_watchlist": GlobalBanksWatchlistProvider,
}

__all__ = [
    "JobSourceProvider",
    "NormalizedJobPosting",
    "PROVIDER_REGISTRY",
    "ProviderMode",
    "RawJobPosting",
    "SourceFetchResult",
]
