from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "local"
    database_url: str = "postgresql+psycopg://skillradar:skillradar@localhost:5432/skillradar"
    db_auto_migrate: bool = True
    redis_url: str = "redis://localhost:6379/0"
    elasticsearch_url: str = "http://localhost:9201"

    elastic_apm_enabled: bool = False
    elastic_apm_service_name: str = "skillradar-api"
    elastic_apm_server_url: str = "http://localhost:8200"
    elastic_apm_secret_token: str = ""
    elastic_apm_api_key: str = ""
    elastic_apm_environment: str = "local"
    elastic_apm_service_version: str = "0.1.0"
    elastic_apm_transaction_sample_rate: float = 1.0
    elastic_apm_capture_body: str = "off"
    elastic_apm_capture_headers: bool = True

    supabase_url: str = "http://localhost:54321"
    supabase_publishable_key: str = Field(default="", validation_alias=AliasChoices("SUPABASE_PUBLISHABLE_KEY", "NEXT_PUBLIC_SUPABASE_ANON_KEY"))
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_issuer: str = ""
    allow_recruiter_self_signup: bool = False
    demo_user_password: str = "DemoPass123!"
    demo_admin_email: str = "demo.admin@example.com"
    demo_seeker_email: str = "demo.seeker@example.com"
    demo_recruiter_email: str = "demo.recruiter@example.com"
    ai_llm_provider: str = "none"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    ai_fallback_provider: str = "none"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    ai_confidence_threshold: float = 0.6
    ai_timeout_seconds: float = 60.0
    ai_embedding_model: str = "BAAI/bge-small-en-v1.5"
    match_use_embeddings: bool = False
    reranker_enabled: bool = False
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_top_n: int = 30
    reranker_weight: float = 0.2
    reranker_timeout_seconds: float = 3.0
    search_hybrid_enabled: bool = True
    search_embedding_dim: int = 384
    search_rrf_k: int = 20
    search_rrf_window: int = 100
    search_min_results: int = 5
    search_semantic_weight: float = 1.0
    search_keyword_weight: float = 1.0
    search_concept_semantic_boost: float = 2.0
    search_salary_boost: float = 1.3
    job_alerts_interval_minutes: int = 15
    agent_shortlist_interval_minutes: int = 60
    agent_max_manual_runs_per_day: int = 3
    agent_nudge_interval_minutes: int = 60
    push_enabled: bool = True
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str = ""
    ingestion_user_agent: str = "SkillRadar job-feed ingestion (+https://github.com/Jagadeeshck/skillradar)"
    ingestion_request_delay_seconds: float = 1.0
    ingestion_regions: str = "uk,eu"
    ingestion_schedule_enabled: bool = True
    ingestion_interval_minutes: int = 360
    ingestion_catchup_after_hours: int = 24
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_countries: str = "gb,de,nl,fr,es,pl"
    adzuna_max_pages: int = 2
    adzuna_category: str = "it-jobs"
    job_stale_after_days: int = 14
    job_close_after_misses: int = 2
    job_close_grace_hours: int = 20
    job_close_max_fraction: float = 0.4
    job_close_min_fetch_fraction: float = 0.5
    job_expire_after_days: int = 30
    web_search_provider: str = Field(default="own", validation_alias=AliasChoices("WEB_DISCOVERY_PROVIDER", "WEB_SEARCH_PROVIDER"))
    web_search_searxng_url: str = ""
    web_search_searxng_dev_enabled: bool = False
    brave_search_api_key: str = ""
    web_search_provider_allows_storage: bool = False
    web_search_daily_budget: int = 100
    web_search_monthly_budget: int = 1000
    own_discovery_max_companies: int = 50
    own_discovery_max_probes: int = 50
    own_discovery_common_crawl_per_host: int = 200
    web_search_user_daily_searches: int = 5
    web_search_user_cooldown_seconds: int = 60
    web_search_cache_seconds: int = 900
    min_salary_sample: int = 5
    review_min_count: int = 5
    review_max_per_day: int = 5
    review_max_reports_per_day: int = 20
    review_reporter_min_age_days: int = 7
    companies_house_api_key: str = ""
    public_rate_limit_per_minute: int = 120
    trust_proxy_headers: bool = False
    resume_max_bytes: int = 5 * 1024 * 1024
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True)


settings = Settings()
