from ingestion.models import ParsedJob


class JobParser:
    source_name: str = "base"

    def can_parse(self, url: str) -> bool:
        raise NotImplementedError

    async def parse(self, url: str) -> list[ParsedJob]:
        raise NotImplementedError
