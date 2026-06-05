from app.services.ingestion.providers.base import ProviderMode
from app.services.ingestion.providers.csv_import import StructuredListProvider


class AshbyProvider(StructuredListProvider):
    provider_name = "ashby"
    supported_modes = {ProviderMode.public_ats_feed, ProviderMode.direct_public_api, ProviderMode.approved_feed}
