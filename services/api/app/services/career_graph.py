"""Staged career graph: profile > role family > location > company > job, built from open live jobs.
Stateless: the caller passes the selection. No padding: thin stages are flagged or shown as empty states.
Job fits come from the context ranker, which reads the resume's work history in memory only (nothing is stored or logged)."""
from __future__ import annotations
from collections import Counter
from typing import Any
from sqlalchemy.orm import Session, joinedload, selectinload
from app.models import AgentPreferences, Company, Job, JobSkill, ResumeProfile
from app.services.career_roles import build_career_roles
from app.services.career_taxonomy import Family, Taxonomy
from app.services.company_profiles import city_key
from app.services.fit_scale import to_percent
from app.services.job_role_index import IndexedJob, JobRoleIndex
from app.services.context_ranker import ResumeScorer
from app.services.job_feedback import load_signal
from app.services.matching import get_embedder
ROLE_NODE_CAP = 6
LOCATION_NODE_CAP = 6
COMPANY_NODE_CAP = 8
JOB_NODE_CAP = 10
ROW_CAP = 50
FEW_OPEN_ROLES = 3
CANDIDATE_JOB_CAP = 300
OTHER_KEY, REMOTE_KEY = "other", "remote"
NO_RESUME_NOTE = "Add a resume to see your fit."
class GraphSelectionError(ValueError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
def _node(node_id: str, kind: str, label: str, **fields: Any) -> dict[str, Any]:
    return {"id": node_id, "kind": kind, "label": label, "fit": None, "open_jobs": None, "tier": None, "flags": [], "href": None, "detail": None, "why": None, "missing": [], **fields}
def _rank(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Best fit first; without a fit (no resume) most open jobs first, then name."""
    return sorted(rows, key=lambda r: (-(r["fit"] if r["fit"] is not None else -1), -(r["open_jobs"] or 0), r["label"].lower(), r["id"]))
def _group_locations(jobs: list[IndexedJob], countries: set[str], modes: set[str]) -> dict[str, dict[str, Any]]:
    """Location key per job: remote, city, else country; groups under FEW_OPEN_ROLES merge into Other locations."""
    groups: dict[str, dict[str, Any]] = {}
    for job in jobs:
        if job.work_mode == "remote":
            key, label = REMOTE_KEY, "Remote"
        elif city_key(job.city):
            key, label = f"city:{city_key(job.city)}", (job.city or "").split(",")[0].strip()
        elif job.country_code:
            key, label = f"country:{job.country_code.upper()}", job.country_code.upper()
        else:
            key, label = OTHER_KEY, "Other locations"
        group = groups.setdefault(key, {"label": label, "jobs": [], "labels": Counter()})
        group["jobs"].append(job)
        group["labels"][label] += 1
    merged: dict[str, dict[str, Any]] = {}
    for key, group in groups.items():
        target = key if len(group["jobs"]) >= FEW_OPEN_ROLES or key == OTHER_KEY else OTHER_KEY
        entry = merged.setdefault(target, {"label": "Other locations" if target == OTHER_KEY else group["labels"].most_common(1)[0][0], "jobs": []})
        entry["jobs"].extend(group["jobs"])
    for entry in merged.values():
        entry["preferred"] = any((j.country_code and j.country_code.upper() in countries) or (j.work_mode in modes) for j in entry["jobs"])
    return merged
def _location_rows(jobs: list[IndexedJob], countries: set[str], modes: set[str]) -> list[dict[str, Any]]:
    groups = _group_locations(jobs, countries, modes)
    rows = [
        _node(key, "location", g["label"], open_jobs=len(g["jobs"]), flags=["In your preferred country or work mode"] if g["preferred"] and (countries or modes) else [])
        for key, g in groups.items()
    ]
    rows.sort(key=lambda r: (r["id"] == OTHER_KEY, not r["flags"], -r["open_jobs"], r["label"].lower()))
    return rows
def _jobs_in(jobs: list[IndexedJob], location: str, countries: set[str], modes: set[str]) -> list[IndexedJob]:
    groups = _group_locations(jobs, countries, modes)
    if location not in groups:
        raise GraphSelectionError(422, "Unknown location for this role")
    return groups[location]["jobs"]
def _fits(db: Session, resume: ResumeProfile | None, prefs: AgentPreferences | None, states: dict[str, str], jobs: list[IndexedJob]) -> tuple[dict[int, dict[str, Any]], dict[int, Job]]:
    """Per job: fit integer 0..100 (context score then to_percent, like /jobs/fit), matched and missing must-have skills."""
    ids = [j.id for j in sorted(jobs, key=lambda j: -j.id)[:CANDIDATE_JOB_CAP]]
    rows = db.query(Job).options(selectinload(Job.skills).joinedload(JobSkill.skill), joinedload(Job.company)).filter(Job.id.in_(ids)).all() if ids else []
    by_id = {job.id: job for job in rows}
    out: dict[int, dict[str, Any]] = {}
    scorer = ResumeScorer(resume, prefs, states, get_embedder(), feedback=load_signal(db, resume.owner_user_id) if resume.owner_user_id else None) if resume is not None else None
    for job in rows:
        if scorer is None:
            out[job.id] = {"fit": None, "matched": [], "missing": []}
            continue
        score = scorer.score(job)
        if score.excluded:  # the user marked this job as not a fit: no row, no weight in the company fit
            out[job.id] = {"fit": None, "matched": [], "missing": [], "excluded": True}
            continue
        out[job.id] = {"fit": score.percent, "matched": sorted(score.matched)[:5], "missing": [*score.missing, *score.missing_nice][:5]}
    return out, by_id
def _company_rows(jobs: list[IndexedJob], fits: dict[int, dict[str, Any]], companies: dict[int, Company]) -> list[dict[str, Any]]:
    per: dict[int, list[IndexedJob]] = {}
    for job in jobs:
        if job.company_id is not None and job.company_id in companies:
            per.setdefault(job.company_id, []).append(job)
    rows = []
    for company_id, items in per.items():
        top = sorted((fits[j.id]["fit"] for j in items if j.id in fits and fits[j.id]["fit"] is not None), reverse=True)[:3]
        fit = to_percent(sum(top) / len(top) / 100) if top else None
        few = len(items) < FEW_OPEN_ROLES
        rows.append(_node(
            str(company_id), "company", companies[company_id].name, fit=fit, open_jobs=len(items), flags=["Few open roles"] if few else [],
            href=f"/companies/{company_id}",
            why=(f"Mean fit of your {len(top)} best-fitting open role{'s' if len(top) != 1 else ''} here." if top else NO_RESUME_NOTE),
        ))
    return _rank(rows)
def _job_rows(jobs: list[IndexedJob], fits: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for job in jobs:
        info = fits.get(job.id, {"fit": None, "matched": [], "missing": []})
        if info.get("excluded"):
            continue
        place = ", ".join(p for p in ((job.city or "").split(",")[0].strip(), job.country_code, job.work_mode) if p)
        why = None
        if info["fit"] is None:
            why = NO_RESUME_NOTE
        elif info["matched"]:
            why = "You already have: " + ", ".join(info["matched"]) + "."
        rows.append(_node(str(job.id), "job", job.title, fit=info["fit"], href=f"/jobs/{job.id}", detail=place or None, why=why, missing=info["missing"]))
    return _rank(rows)
def _role_node(item: dict[str, Any]) -> dict[str, Any]:
    return _node(item["id"], "role", item["label"], fit=item["score"], open_jobs=item["open_jobs"], tier=item["tier"], why=item["why"], missing=[g["term"] for g in item["gaps"]][:5])
def _alert(family: Family) -> dict[str, Any]:
    keyword = family.job_title_patterns[0] if family.job_title_patterns else family.label
    return {"name": f"{family.label} roles", "criteria": {"keyword": keyword}}
def build_graph(
    db: Session,
    resume: ResumeProfile | None,
    prefs: AgentPreferences | None,
    states: dict[str, str],
    taxonomy: Taxonomy,
    index: JobRoleIndex,
    role: str | None = None,
    location: str | None = None,
    company_id: int | None = None,
) -> dict[str, Any]:
    if location and not role:
        raise GraphSelectionError(422, "location needs a role")
    if company_id is not None and not location:
        raise GraphSelectionError(422, "company_id needs a location")
    roles = build_career_roles(db, resume, prefs, states, taxonomy, index)
    needs_resume = roles["needs_resume"]
    countries = {c.upper() for c in (prefs.countries or [])} if prefs else set()
    modes = {m.lower() for m in (prefs.work_modes or [])} if prefs else set()
    options = [_role_node(i) for i in roles["items"] + roles["explore"]]
    base = {"needs_resume": needs_resume, "taxonomy_version": taxonomy.version, "roles": options}
    profile = _node("profile", "profile", "Your profile", why=NO_RESUME_NOTE if needs_resume else None)
    crumbs: list[dict[str, Any]] = [{"level": "profile", "id": None, "label": "Profile"}]
    if role is None:
        rows = options[:ROW_CAP]
        nodes = [_role_node(i) for i in roles["items"]][:ROLE_NODE_CAP]
        empty = None
        if not nodes:
            empty = {"code": "no_roles", "message": "Add a resume to see the roles you fit, or explore a role." if needs_resume else "No role has enough evidence in your resume yet. Explore a role to see its open jobs.", "alert": None}
        return {**base, "level": "role", "breadcrumb": crumbs, "nodes": [profile, *nodes], "edges": [{"source": "profile", "target": n["id"]} for n in nodes], "rows": rows, "open_jobs_basis": roles["open_jobs_total"], "empty": empty}
    family = taxonomy.get(role)
    if family is None:
        raise GraphSelectionError(422, "Unknown role family")
    if states.get(role) == "hidden":
        raise GraphSelectionError(422, "This role is hidden")
    item = next((i for i in roles["items"] + roles["explore"] + roles["not_enough_evidence"] if i["id"] == role), None)
    role_node = _role_node(item) if item else _node(family.id, "role", family.label)
    crumbs.append({"level": "role", "id": family.id, "label": family.label})
    family_jobs = index.for_family(family.id)
    chain = [profile, role_node]
    edges = [{"source": "profile", "target": role_node["id"]}]
    if not family_jobs:
        empty = {"code": "no_open_roles", "message": "No open roles for this at the moment.", "alert": _alert(family)}
        return {**base, "level": "location", "breadcrumb": crumbs, "nodes": chain, "edges": edges, "rows": [], "open_jobs_basis": 0, "empty": empty}
    if location is None:
        rows = _location_rows(family_jobs, countries, modes)
        nodes = rows[:LOCATION_NODE_CAP]
        return {**base, "level": "location", "breadcrumb": crumbs, "nodes": [*chain, *nodes], "edges": edges + [{"source": role_node["id"], "target": n["id"]} for n in nodes], "rows": rows[:ROW_CAP], "open_jobs_basis": len(family_jobs), "empty": None}
    location_jobs = _jobs_in(family_jobs, location, countries, modes)
    loc_row = next(r for r in _location_rows(family_jobs, countries, modes) if r["id"] == location)
    crumbs.append({"level": "location", "id": location, "label": loc_row["label"]})
    chain.append(loc_row)
    edges.append({"source": role_node["id"], "target": location})
    fits, loaded = _fits(db, resume, prefs, states, location_jobs)
    companies = {j.company_id: j.company for j in loaded.values() if j.company_id is not None and j.company is not None}
    if company_id is None:
        rows = _company_rows(location_jobs, fits, companies)
        nodes = rows[:COMPANY_NODE_CAP]
        empty = None if rows else {"code": "no_companies", "message": "No open roles here are linked to a company yet.", "alert": _alert(family)}
        return {**base, "level": "company", "breadcrumb": crumbs, "nodes": [*chain, *nodes], "edges": edges + [{"source": location, "target": n["id"]} for n in nodes], "rows": rows[:ROW_CAP], "open_jobs_basis": len(location_jobs), "empty": empty}
    company_jobs = [j for j in location_jobs if j.company_id == company_id]
    company_row = next((r for r in _company_rows(location_jobs, fits, companies) if r["id"] == str(company_id)), None)
    if company_row is None:
        raise GraphSelectionError(404, "Company has no open roles for this selection")
    crumbs.append({"level": "company", "id": str(company_id), "label": company_row["label"]})
    chain.append(company_row)
    edges.append({"source": location, "target": company_row["id"]})
    rows = _job_rows(company_jobs, fits)
    nodes = rows[:JOB_NODE_CAP]
    return {**base, "level": "job", "breadcrumb": crumbs, "nodes": [*chain, *nodes], "edges": edges + [{"source": company_row["id"], "target": n["id"]} for n in nodes], "rows": rows[:ROW_CAP], "open_jobs_basis": len(company_jobs), "empty": None}
