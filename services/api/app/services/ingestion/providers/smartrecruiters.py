from app.services.ingestion.providers.base import ProviderMode
from app.services.ingestion.providers.csv_import import StructuredListProvider


class SmartRecruitersProvider(StructuredListProvider):
    provider_name = "smartrecruiters"
    supported_modes = {ProviderMode.public_ats_feed, ProviderMode.direct_public_api, ProviderMode.approved_feed}
