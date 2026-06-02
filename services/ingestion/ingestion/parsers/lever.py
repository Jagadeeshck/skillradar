from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class LeverParser(JobParser):
    source_name = "lever"

    def can_parse(self, url: str) -> bool:
        return "lever" in url.lower()

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
