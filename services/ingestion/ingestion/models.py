from pydantic import BaseModel, HttpUrl


class ParsedJob(BaseModel):
    source: str
    external_job_id: str | None = None
    title: str
    description: str
    company_name: str | None = None
    city: str | None = None
    country: str | None = None
    apply_url: HttpUrl | None = None
