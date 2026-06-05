from app.services.ingestion.providers.base import ProviderMode, SourceFetchResult
from app.services.ingestion.providers.csv_import import StructuredListProvider


class MockLinkedInProvider(StructuredListProvider):
    provider_name = "mock_linkedin"
    supported_modes = {ProviderMode.mock, ProviderMode.manual_export, ProviderMode.approved_partner_api, ProviderMode.approved_feed, ProviderMode.user_uploaded_csv, ProviderMode.user_uploaded_json}

    def fetch(self, config):
        # TODO: Replace only with LinkedIn-approved partner API/feed/manual-export integrations. Do not scrape LinkedIn pages.
        mode = self._mode(config, ProviderMode.mock)
        jobs = config.get("jobs") or [
            {"id": "linkedin-mock-1", "company_name": "LinkedIn Mock Bank", "title": "Mock Global Markets Platform Engineer", "description": "POC mock job requiring Python, Kafka, AWS and Kubernetes.", "city": "New York", "country": "US", "remote_policy": "hybrid", "apply_url": "https://example.com/mock/linkedin/1"},
            {"id": "linkedin-mock-2", "company_name": "LinkedIn Mock Bank", "title": "Mock Search Reliability Engineer", "description": "POC mock job requiring Elasticsearch, Java and observability.", "city": "London", "country": "UK", "remote_policy": "hybrid", "apply_url": "https://example.com/mock/linkedin/2"},
        ]
        limit = int(config.get("limit") or len(jobs))
        jobs = jobs[:limit]
        return SourceFetchResult(source="mock_linkedin", provider=self.provider_name, mode=mode, payload=jobs, jobs_found=len(jobs), metadata={"compliance_status": "mock_only"})
