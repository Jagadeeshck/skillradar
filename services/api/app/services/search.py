from elasticsearch import Elasticsearch

from app.core.config import settings

JOB_INDEX_NAME = "skillradar_jobs"
JOB_INDEX_DESIGN = {
    "mappings": {
        "properties": {
            "title": {"type": "text"},
            "description": {"type": "text"},
            "company_name": {"type": "keyword"},
            "city": {"type": "keyword"},
            "country": {"type": "keyword"},
            "remote_policy": {"type": "keyword"},
            "role_family": {"type": "keyword"},
            "skills": {"type": "keyword"},
            "skillradar_score": {"type": "integer"},
            "posted_date": {"type": "date"},
        }
    }
}


def get_elasticsearch_client() -> Elasticsearch:
    return Elasticsearch(settings.elasticsearch_url)
