import logging
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.agent import router as agent_router
from app.api.extension import extension_router, extension_tokens_router
from app.api.push import router as push_router
from app.api.application_documents import router as application_documents_router
from app.api.companies import router as companies_router
from app.api.company_boards import router as company_boards_router
from app.api.company_reviews import router as company_reviews_router
from app.api.career import router as career_router
from app.api.graph import router as graph_router
from app.api.insights import router as insights_router
from app.api.interview import router as interview_router
from app.api.job_feedback import router as job_feedback_router
from app.api.job_search import router as job_search_router
from app.api.job_freshness import router as job_freshness_router
from app.api.job_seeker import alerts_router, applications_router, match_router, notifications_router
from app.api.learning import admin_router as learning_admin_router
from app.api.learning import router as learning_router
from app.api.learning import skills_router
from app.api.people_search import router as people_search_router
from app.api.profile import router as profile_router
from app.api.resume_documents import router as resume_documents_router
from app.api.resumes import router as resumes_router
from app.api.resume_tools import router as resume_tools_router
from app.api.routes import router
from app.api.study_plans import router as study_plans_router
from app.api.users import router as users_router
from app.api.web_discovery import admin_router as web_discovery_admin_router, router as web_discovery_router
from app.core.apm import configure_elastic_apm
from app.core.logging import ECSAccessLogMiddleware, configure_logging
from app.core.config import settings
from app.db.migrate import upgrade_or_adopt
from app.db.session import engine
from app.services.people_search import CandidateSearchService
from app.services.search import JobSearchIndexer

configure_logging()

app = FastAPI(title="SkillRadar API", version="0.2.0")
configure_elastic_apm(app)
app.add_middleware(ECSAccessLogMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# companies_router first: /companies/graph and /companies/recommended must win over /companies/{company_id}.
app.include_router(companies_router)
app.include_router(company_reviews_router)
# job_search_router before routes.router: /jobs/search and /jobs/fit must win over /jobs/{job_id}.
app.include_router(job_feedback_router)
app.include_router(job_search_router)
app.include_router(job_freshness_router)
app.include_router(web_discovery_router)
app.include_router(web_discovery_admin_router)
app.include_router(profile_router)
app.include_router(router)
app.include_router(people_search_router)
app.include_router(users_router)
app.include_router(admin_router)
app.include_router(company_boards_router)
app.include_router(insights_router)
app.include_router(learning_admin_router)
app.include_router(learning_router)
app.include_router(skills_router)
app.include_router(study_plans_router)
app.include_router(match_router)
app.include_router(applications_router)
app.include_router(alerts_router)
app.include_router(notifications_router)
app.include_router(resume_tools_router)
app.include_router(resume_documents_router)
app.include_router(resumes_router)
app.include_router(application_documents_router)
app.include_router(interview_router)
app.include_router(graph_router)
app.include_router(career_router)
app.include_router(agent_router)
app.include_router(push_router)
app.include_router(extension_tokens_router)
app.include_router(extension_router)


def warn_if_app_env_unset() -> None:
    """APP_ENV defaults to 'local'. Production deployments must set it explicitly; the demo bootstrap relies on it as one of its two guards."""
    if "app_env" not in settings.model_fields_set:
        logging.getLogger(__name__).warning("APP_ENV is not set, so the default 'local' applies. Set APP_ENV explicitly in production.")
@app.on_event("startup")
def bootstrap_local_services() -> None:
    warn_if_app_env_unset()
    if settings.db_auto_migrate:
        upgrade_or_adopt(engine)
    JobSearchIndexer().ensure_index()
    CandidateSearchService().ensure_index()

    from app.services.resume_scoring import warm_up_models
    threading.Thread(target=warm_up_models, name="resume-scoring-warm-up", daemon=True).start()
    if settings.reranker_enabled:
        from app.services.reranker import warm_up
        threading.Thread(target=warm_up, name="reranker-warm-up", daemon=True).start()
