from app.services.ingestion.providers.base import ProviderMode, SourceFetchResult
from app.services.ingestion.providers.csv_import import StructuredListProvider


class MockIndeedProvider(StructuredListProvider):
    provider_name = "mock_indeed"
    supported_modes = {ProviderMode.mock, ProviderMode.manual_export, ProviderMode.approved_partner_api, ProviderMode.approved_feed, ProviderMode.user_uploaded_csv, ProviderMode.user_uploaded_json}

    def fetch(self, config):
        # TODO: Replace only with Indeed-approved partner API/feed/manual-export integrations. Do not scrape Indeed pages.
        mode = self._mode(config, ProviderMode.mock)
        jobs = config.get("jobs") or [
            {"id": "indeed-mock-1", "company_name": "Indeed Mock Capital", "title": "Mock Data Platform Engineer", "description": "POC mock job requiring Python, SQL, Spark and Airflow.", "city": "Toronto", "country": "CA", "remote_policy": "hybrid", "apply_url": "https://example.com/mock/indeed/1"},
            {"id": "indeed-mock-2", "company_name": "Indeed Mock Capital", "title": "Mock Cloud Security Engineer", "description": "POC mock job requiring AWS, Terraform and Kubernetes security.", "city": "Singapore", "country": "SG", "remote_policy": "onsite", "apply_url": "https://example.com/mock/indeed/2"},
        ]
        limit = int(config.get("limit") or len(jobs))
        jobs = jobs[:limit]
        return SourceFetchResult(source="mock_indeed", provider=self.provider_name, mode=mode, payload=jobs, jobs_found=len(jobs), metadata={"compliance_status": "mock_only"})
