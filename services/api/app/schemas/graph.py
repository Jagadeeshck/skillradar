from __future__ import annotations
from typing import Literal
from pydantic import BaseModel
class GraphResource(BaseModel):
    id: int
    title: str
    url: str
    provider: str
    type: str
    level: str
    is_free: bool
    est_hours: int | None = None
class GraphNode(BaseModel):
    """One node of the skill network. Fields not used by the node type stay null."""
    id: str
    type: Literal["user", "skill", "job", "cluster"]
    label: str
    status: Literal["strong", "partial", "missing"] | None = None
    score: float | None = None
    # skill nodes
    category: str | None = None
    jobs_requiring: int | None = None
    jobs_unlocked: int | None = None
    resources: list[GraphResource] | None = None
    # job nodes
    job_id: int | None = None
    title: str | None = None
    company: str | None = None
    country_code: str | None = None
    work_mode: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    apply_url: str | None = None
    role_family: str | None = None
    # cluster nodes
    count: int | None = None
    avg_score: float | None = None
class GraphEdge(BaseModel):
    source: str
    target: str
    weight: float
class SkillNetworkResponse(BaseModel):
    resume_profile_id: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    limit: int
    total_jobs: int
    shown_jobs: int
    clustered_jobs: int
