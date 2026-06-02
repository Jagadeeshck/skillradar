from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.db.base import Base
from app.db.session import engine
from app.services.search import JobSearchIndexer

app = FastAPI(title="SkillRadar API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def bootstrap_local_services() -> None:
    Base.metadata.create_all(bind=engine)
    JobSearchIndexer().ensure_index()
