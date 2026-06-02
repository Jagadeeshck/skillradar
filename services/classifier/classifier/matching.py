class JobMatchingService:
    """Placeholder for resume-to-job matching and recommendation explanations."""

    def score(self, resume_skills: list[str], job_skills: list[str]) -> float:
        if not job_skills:
            return 0.0
        overlap = set(skill.lower() for skill in resume_skills) & set(skill.lower() for skill in job_skills)
        return len(overlap) / len(set(skill.lower() for skill in job_skills))
