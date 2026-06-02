from ingestion.models import ParsedJob
from ingestion.parsers.base import JobParser


class GenericHtmlParser(JobParser):
    source_name = "generic_html"

    def can_parse(self, url: str) -> bool:
        return True

    async def parse(self, url: str) -> list[ParsedJob]:
        _ = url
        return []
