"""Owner-run, local only: how well do the current top matches fit one signed-in user's own latest resume?
Usage:
  python -m app.scripts.fit_report --email you@example.com [--limit 20] [--hybrid] [--labels-out labels.csv]
  python -m app.scripts.fit_report --email you@example.com --labels-in labels.csv
Reads the user's latest resume and the open jobs and writes nothing to the database. Output is job id, title, company, fit %, role family,
seniority and reason codes only. It never prints resume text, the resume skill list, the email or any user row.
--labels-out writes a CSV (job_id, title, label) to fill in by hand: 2 relevant, 1 acceptable, 0 irrelevant.
--labels-in reads that CSV and prints precision@10, nDCG@10 and the bad-in-top-10 rate for the ranking as it is now.
"""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session
from app.models import User
from app.services.fit_scale import to_percent
from app.services.matching_eval import K, bad_rate_at_k, precision_at_k
from app.services.search_eval import ndcg_at_k
from app.services.semantic_profile import FitItem, fit_jobs
def reason_codes(item: FitItem) -> list[str]:
    """Short codes from the score parts only (no resume text, no skill names)."""
    c = item.components
    codes = []
    if c.get("family", 0) >= 0.85:
        codes.append("role_family")
    elif c.get("family", 0) >= 0.5:
        codes.append("adjacent_role")
    if c.get("must_have", 0) >= 0.8:
        codes.append("must_haves")
    elif c.get("must_have", 0) >= 0.5:
        codes.append("some_must_haves")
    if c.get("seniority", 0) >= 1.0:
        codes.append("seniority_fit")
    if c.get("domain", 0) >= 1.0:
        codes.append("domain")
    codes += [f"level_{item.level}", f"retrieved_by_{item.match_type}"]
    return list(dict.fromkeys(codes))
def build_rows(db: Session, email: str, limit: int, es: Any = None, embedder: Any = None) -> list[dict[str, Any]]:
    """Ranked rows for the user with this email. Raises LookupError when the user or a resume is missing (the message never contains the email)."""
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise LookupError("no user with that email")
    result = fit_jobs(db, user, limit, es, embedder)
    if result.needs_resume:
        raise LookupError("that user has no resume")
    return [
        {
            "job_id": item.job.id,
            "title": item.job.title,
            "company": item.job.company.name if item.job.company else "",
            "fit": to_percent(item.fit),
            "role_family": item.job.role_family or "",
            "seniority": item.job.seniority or "",
            "reasons": reason_codes(item),
        }
        for item in result.items
    ]
def format_rows(rows: list[dict[str, Any]]) -> str:
    lines = [f"{'id':>6} {'fit':>4}  {'role family':<28} {'seniority':<10} title | company | reasons"]
    for row in rows:
        lines.append(f"{row['job_id']:>6} {row['fit']:>3}%  {row['role_family'][:28]:<28} {row['seniority'][:10]:<10} {row['title']} | {row['company']} | {', '.join(row['reasons'])}")
    return "\n".join(lines)
def write_labels_template(rows: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["job_id", "title", "label"])
        for row in rows:
            writer.writerow([row["job_id"], row["title"], ""])
def read_labels(path: Path) -> dict[str, int]:
    labels: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            value = (record.get("label") or "").strip()
            if value in {"0", "1", "2"}:
                labels[str(record["job_id"]).strip()] = int(value)
    return labels
def score_labels(rows: list[dict[str, Any]], labels: dict[str, int]) -> dict[str, float]:
    """Metrics over the top K rows that have a label; unlabelled rows are skipped and counted."""
    labelled = [row for row in rows if str(row["job_id"]) in labels]
    grades = [labels[str(row["job_id"])] for row in labelled]
    ids = [row["job_id"] for row in labelled]
    return {
        "labelled": float(len(labelled)),
        "unlabelled": float(len(rows) - len(labelled)),
        "precision": precision_at_k(grades),
        "strict_precision": precision_at_k(grades, strict=True),
        "ndcg": ndcg_at_k(ids, labels),
        "bad_rate": bad_rate_at_k(grades),
    }
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True, help="email of the signed-in user whose latest resume is used")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--hybrid", action="store_true", help="use Elasticsearch kNN and the embedding model as the API does (read only)")
    parser.add_argument("--labels-out", type=Path, help="write a CSV template to label by hand")
    parser.add_argument("--labels-in", type=Path, help="score the current ranking against your labels")
    args = parser.parse_args()
    from app.db.session import SessionLocal
    es = embedder = None
    if args.hybrid:
        from app.services.embeddings_runtime import get_search_embedder
        from app.services.search import JobSearchIndexer
        es, embedder = JobSearchIndexer(), get_search_embedder()
    with SessionLocal() as db:
        try:
            rows = build_rows(db, args.email, max(args.limit, K), es, embedder)
        except LookupError as exc:
            raise SystemExit(str(exc)) from None
    print(format_rows(rows))
    if args.labels_out:
        write_labels_template(rows, args.labels_out)
        print(f"\nwrote {args.labels_out}")
    if args.labels_in:
        metrics = score_labels(rows, read_labels(args.labels_in))
        print(f"\nlabelled in list: {int(metrics['labelled'])}, unlabelled: {int(metrics['unlabelled'])}")
        print(f"P@{K} {metrics['precision']:.2f}  strict P@{K} {metrics['strict_precision']:.2f}  nDCG@{K} {metrics['ndcg']:.3f}  bad in top {K} {metrics['bad_rate']:.2f}")
if __name__ == "__main__":
    main()
