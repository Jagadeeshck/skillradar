from __future__ import annotations

import pytest

from app.services.ats_detect import apply_route, detect_ats


@pytest.mark.parametrize(
    ("url", "ats"),
    [
        ("https://boards.greenhouse.io/acme/jobs/1", "greenhouse"),
        ("https://job-boards.greenhouse.io/acme/jobs/1", "greenhouse"),
        ("https://jobs.lever.co/acme/abc", "lever"),
        ("https://jobs.ashbyhq.com/acme/abc", "ashby"),
        ("https://jobs.smartrecruiters.com/Acme/123", "smartrecruiters"),
        ("https://apply.workable.com/acme/j/ABC/", "workable"),
        ("https://acme.wd3.myworkdayjobs.com/en-US/careers/job/x", "workday"),
        ("https://acme.taleo.net/careersection/2/jobdetail.ftl", "oracle"),
        ("https://acme.fa.us2.oraclecloud.com/hcmUI/CandidateExperience", "oracle"),
        ("HTTPS://BOARDS.GREENHOUSE.IO/acme", "greenhouse"),
    ],
)
def test_supported_hosts_use_the_extension_route(url, ats):
    assert detect_ats(url) == ats
    assert apply_route(url) == {"ats": ats, "route": "extension"}


@pytest.mark.parametrize(
    "url",
    ["https://careers.example.test/apply", "https://evil.example.test/boards.greenhouse.io", "https://notgreenhouse.io/x", "https://myworkdayjobs.com.evil.test/x", "ftp://boards.greenhouse.io/x"],
)
def test_other_urls_open_the_apply_page(url):
    assert apply_route(url) in ({"ats": "other", "route": "open_apply_page"}, {"ats": "other", "route": "copy_paste"})
    assert apply_route(url)["ats"] == "other"


def test_other_http_url_opens_apply_page():
    assert apply_route("https://careers.example.test/apply") == {"ats": "other", "route": "open_apply_page"}


@pytest.mark.parametrize("url", [None, "", "   ", "not a url"])
def test_no_url_means_copy_paste(url):
    assert apply_route(url) == {"ats": "other", "route": "copy_paste"}


def test_no_api_route_exists():
    from app.schemas.agent import ApplyRoute

    assert set(ApplyRoute.__args__) == {"extension", "open_apply_page", "copy_paste"}
