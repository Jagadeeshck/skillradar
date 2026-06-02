from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class AshbyParser(JobParser):
    source_name = "ashby"

    def can_parse(self, url: str) -> bool:
        return "ashby" in url.lower()

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
