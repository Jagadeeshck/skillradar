from ingestion.models import ParsedJob
from ingestion.parsers.ashby import AshbyParser
from ingestion.parsers.base import JobParser
from ingestion.parsers.generic_html import GenericHtmlParser
from ingestion.parsers.greenhouse import GreenhouseParser
from ingestion.parsers.lever import LeverParser
from ingestion.parsers.smartrecruiters import SmartRecruitersParser
from ingestion.parsers.workday import WorkdayParser

PARSERS: list[JobParser] = [
    GreenhouseParser(),
    LeverParser(),
    AshbyParser(),
    SmartRecruitersParser(),
    WorkdayParser(),
    GenericHtmlParser(),
]

# Restricted job boards such as Indeed, Glassdoor, LinkedIn, and similar sources
# are intentionally not scraped directly. SkillRadar should integrate with them
# only through APIs, partnerships, user-provided exports, or another explicit
# terms-compliant path that respects robots policies and source terms of service.


async def ingest_manual_url(url: str) -> list[ParsedJob]:
    for parser in PARSERS:
        if parser.can_parse(url):
            return await parser.parse(url)
    return await GenericHtmlParser().parse(url)
