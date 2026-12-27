"""Profile completeness: how much of a usable CV profile the stored resume provides."""
from __future__ import annotations
from typing import Any
ITEMS: tuple[tuple[str, str, str], ...] = (
    ("email", "Email address", "Add an email address to the top of your CV."),
    ("phone", "Phone number", "Add a phone number to the top of your CV."),
    ("location", "Location", "Add your town or city and country."),
    ("summary", "Personal profile", "Add a 2 to 3 line personal profile."),
    ("experience", "Work experience with dates", "List your roles with start and end dates."),
    ("achievements", "Achievement bullets", "Add bullets under each role that describe what you delivered."),
    ("education", "Education", "Add your education."),
    ("skills", "Skills (5 or more)", "List at least 5 skills you really have."),
    ("target_roles", "Target roles detected", "Mention the kind of role you want in your profile or job titles."),
)
def profile_completeness(profile: Any, structure: dict[str, Any]) -> dict[str, Any]:
    contact = structure.get("contact", {})
    experience = structure.get("experience", [])
    skills = set(profile.extracted_skills or []) | set(structure.get("skills", []))
    done = {
        "email": bool(contact.get("email")),
        "phone": bool(contact.get("phone")),
        "location": bool(contact.get("location")),
        "summary": bool(structure.get("summary")),
        "experience": any(e.get("start") and e.get("end") for e in experience),
        "achievements": sum(len(e.get("bullets", [])) for e in experience) >= 3,
        "education": bool(structure.get("education")) or bool(profile.education),
        "skills": len(skills) >= 5,
        "target_roles": bool(profile.target_roles),
    }
    items = [{"id": key, "label": label, "done": done[key], "hint": None if done[key] else hint} for key, label, hint in ITEMS]
    percent = round(sum(1 for item in items if item["done"]) / len(items) * 100)
    return {"percent": percent, "items": items, "missing": [item["id"] for item in items if not item["done"]]}
