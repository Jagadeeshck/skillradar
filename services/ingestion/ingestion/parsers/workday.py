from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class WorkdayParser(JobParser):
    source_name = "workday"

    def can_parse(self, url: str) -> bool:
        return "workday" in url.lower()

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
