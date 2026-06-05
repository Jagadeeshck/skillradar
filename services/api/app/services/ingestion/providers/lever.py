from app.services.ingestion.lever import LeverClient
from app.services.ingestion.providers._compat import ExistingClientProvider


class LeverProvider(ExistingClientProvider):
    provider_name = "lever"
    client_cls = LeverClient
