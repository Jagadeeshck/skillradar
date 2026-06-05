from app.services.ingestion.greenhouse import GreenhouseClient
from app.services.ingestion.providers._compat import ExistingClientProvider


class GreenhouseProvider(ExistingClientProvider):
    provider_name = "greenhouse"
    client_cls = GreenhouseClient
