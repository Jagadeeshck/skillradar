from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class SmartRecruitersParser(JobParser):
    source_name = "smartrecruiters"

    def can_parse(self, url: str) -> bool:
        return "smartrecruiters" in url.lower()

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
