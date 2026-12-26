from __future__ import annotations
import pytest
from app.services.regions import REGIONS, resolve_location
def test_registry_has_uk_and_eu() -> None:
    assert REGIONS["uk"].countries == ("GB",)
    assert {"DE", "NL", "IE", "FR", "ES", "PL"} <= set(REGIONS["eu"].countries)
@pytest.mark.parametrize(
    ("city", "country", "text", "expected"),
    [
        ("London", None, None, ("GB", "uk")),
        ("Manchester", "UK", None, ("GB", "uk")),
        (None, None, "Edinburgh, Scotland", ("GB", "uk")),
        (None, None, "London, United Kingdom", ("GB", "uk")),
        ("Berlin", None, None, ("DE", "eu")),
        (None, None, "Munich, Germany", ("DE", "eu")),
        ("Amsterdam", "Netherlands", None, ("NL", "eu")),
        ("Dublin", None, None, ("IE", "eu")),
        (None, None, "Cork, Ireland", ("IE", "eu")),
        ("Paris", "France", None, ("FR", "eu")),
        ("Barcelona", None, None, ("ES", "eu")),
        (None, None, "Madrid, Spain", ("ES", "eu")),
        ("Warsaw", None, None, ("PL", "eu")),
        (None, None, "Kraków, Poland", ("PL", "eu")),
        (None, None, "Remote - Europe", (None, "eu")),
        (None, None, "EMEA", (None, "eu")),
        (None, None, "Remote (EU)", (None, "eu")),
        ("Remote", "Europe", None, (None, "eu")),
        ("New York", "US", None, ("US", None)),
        (None, None, "San Francisco, CA, USA", ("US", None)),
        (None, None, "Somewhere unknown", (None, None)),
        (None, None, None, (None, None)),
    ],
)
def test_resolve_location(city, country, text, expected) -> None:  # type: ignore[no-untyped-def]
    assert resolve_location(city, country, text) == expected
