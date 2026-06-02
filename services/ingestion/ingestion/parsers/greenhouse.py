from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class GreenhouseParser(JobParser):
    source_name = "greenhouse"

    def can_parse(self, url: str) -> bool:
        return "greenhouse" in url.lower()

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
