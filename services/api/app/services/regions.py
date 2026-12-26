from __future__ import annotations
import re
from dataclasses import dataclass
@dataclass(frozen=True, slots=True)
class Region:
    code: str
    label: str
    countries: tuple[str, ...]
    default_currency: str
# Adding a region means adding one entry here (plus names/cities below for its countries).
REGIONS: dict[str, Region] = {
    "uk": Region("uk", "United Kingdom", ("GB",), "GBP"),
    "eu": Region(
        "eu",
        "Europe",
        ("DE", "NL", "IE", "FR", "ES", "PL", "BE", "AT", "CH", "IT", "PT", "SE", "DK", "NO", "FI", "CZ", "LU", "EE", "LV", "LT", "RO", "GR", "HU", "BG", "HR", "SK", "SI", "IS", "MT", "CY"),
        "EUR",
    ),
}
COUNTRY_TO_REGION: dict[str, str] = {country: region.code for region in REGIONS.values() for country in region.countries}
# Country names, aliases and ISO codes (lowercase) -> ISO-2. Includes some non-registry countries so they resolve as "outside".
_COUNTRY_NAMES: dict[str, str] = {
    "gb": "GB", "uk": "GB", "u.k.": "GB", "united kingdom": "GB", "great britain": "GB", "britain": "GB", "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "de": "DE", "germany": "DE", "deutschland": "DE",
    "nl": "NL", "netherlands": "NL", "the netherlands": "NL", "holland": "NL",
    "ie": "IE", "ireland": "IE", "republic of ireland": "IE",
    "fr": "FR", "france": "FR",
    "es": "ES", "spain": "ES", "espana": "ES", "españa": "ES",
    "pl": "PL", "poland": "PL", "polska": "PL",
    "be": "BE", "belgium": "BE",
    "at": "AT", "austria": "AT",
    "ch": "CH", "switzerland": "CH",
    "it": "IT", "italy": "IT",
    "pt": "PT", "portugal": "PT",
    "se": "SE", "sweden": "SE",
    "dk": "DK", "denmark": "DK",
    "no": "NO", "norway": "NO",
    "fi": "FI", "finland": "FI",
    "cz": "CZ", "czechia": "CZ", "czech republic": "CZ",
    "lu": "LU", "luxembourg": "LU",
    "ee": "EE", "estonia": "EE",
    "lv": "LV", "latvia": "LV",
    "lt": "LT", "lithuania": "LT",
    "ro": "RO", "romania": "RO",
    "gr": "GR", "greece": "GR",
    "hu": "HU", "hungary": "HU",
    "bg": "BG", "bulgaria": "BG",
    "hr": "HR", "croatia": "HR",
    "sk": "SK", "slovakia": "SK",
    "si": "SI", "slovenia": "SI",
    "is": "IS", "iceland": "IS",
    "mt": "MT", "malta": "MT",
    "cy": "CY", "cyprus": "CY",
    "us": "US", "usa": "US", "u.s.": "US", "united states": "US", "united states of america": "US",
    "ca": "CA", "canada": "CA",
    "in": "IN", "india": "IN",
    "au": "AU", "australia": "AU",
    "sg": "SG", "singapore": "SG",
    "jp": "JP", "japan": "JP",
    "br": "BR", "brazil": "BR",
    "mx": "MX", "mexico": "MX",
    "il": "IL", "israel": "IL",
    "ae": "AE", "united arab emirates": "AE", "uae": "AE",
}
# Major cities (lowercase) -> ISO-2.
_CITIES: dict[str, str] = {}
for _country, _names in {
    "GB": "london,manchester,birmingham,leeds,glasgow,edinburgh,bristol,liverpool,sheffield,newcastle,nottingham,cambridge,oxford,cardiff,belfast,reading,brighton,southampton,leicester,aberdeen,milton keynes,slough,bath,exeter",
    "DE": "berlin,munich,münchen,hamburg,frankfurt,cologne,köln,stuttgart,düsseldorf,dusseldorf,leipzig,dresden,nuremberg,nürnberg,hannover,bonn,karlsruhe,potsdam",
    "NL": "amsterdam,rotterdam,the hague,den haag,utrecht,eindhoven,delft,groningen,leiden,haarlem,breda,almere",
    "IE": "dublin,cork,galway,limerick,waterford",
    "FR": "paris,lyon,marseille,toulouse,nice,nantes,bordeaux,lille,strasbourg,rennes,montpellier,grenoble",
    "ES": "madrid,barcelona,valencia,seville,sevilla,malaga,málaga,bilbao,zaragoza,palma",
    "PL": "warsaw,warszawa,krakow,kraków,wroclaw,wrocław,gdansk,gdańsk,poznan,poznań,lodz,łódź,katowice,szczecin",
    "SE": "stockholm,gothenburg,göteborg,malmö,malmo",
    "DK": "copenhagen,aarhus",
    "PT": "lisbon,lisboa,porto",
    "IT": "milan,milano,rome,roma,turin,torino",
    "BE": "brussels,antwerp,ghent",
    "AT": "vienna,wien,graz",
    "CH": "zurich,zürich,geneva,basel,lausanne",
    "FI": "helsinki,espoo,tampere",
    "NO": "oslo,bergen",
    "CZ": "prague,praha,brno",
    "LU": "luxembourg city",
    "US": "new york,san francisco,seattle,austin,boston,chicago,los angeles,denver,atlanta,palo alto,mountain view,san jose",
    "CA": "toronto,vancouver,montreal",
    "IN": "bangalore,bengaluru,mumbai,hyderabad,pune,chennai,delhi",
}.items():
    for _name in _names.split(","):
        _CITIES[_name.strip()] = _country
_EU_REMOTE_STRICT_RE = re.compile(r"\b(europe|emea|eu|eea|european union)\b", re.IGNORECASE)
_SPLIT_RE = re.compile(r"[,;/|()\-–]|\s{2,}")
def region_for_country(country_code: str | None) -> str | None:
    return COUNTRY_TO_REGION.get(country_code.upper()) if country_code else None
def _lookup(token: str) -> str | None:
    key = token.strip().lower().strip(".")
    if not key:
        return None
    if key in _COUNTRY_NAMES:
        return _COUNTRY_NAMES[key]
    return _CITIES.get(key)
def resolve_location(city: str | None, country: str | None, location_text: str | None = None) -> tuple[str | None, str | None]:
    """Return (country_code, region). Country wins over city, then free text tokens.

    "Europe/EMEA/EU" remote text with no resolvable country gives (None, "eu").
    Unresolved input gives (None, None).
    """
    for value in (country, city):
        if value:
            code = _lookup(value)
            if code:
                return code, region_for_country(code)
    if location_text:
        tokens = [part for part in _SPLIT_RE.split(location_text) if part and part.strip()]
        # Prefer the last token (usually the country), then the rest left to right.
        for token in [tokens[-1], *tokens[:-1]] if tokens else []:
            code = _lookup(token)
            if code:
                return code, region_for_country(code)
        # Multi-word names such as "London, United Kingdom" are handled above; try whole-text containment.
        lowered = location_text.lower()
        for name, code in _COUNTRY_NAMES.items():
            if len(name) > 3 and re.search(rf"\b{re.escape(name)}\b", lowered):
                return code, region_for_country(code)
    for value in (location_text, city, country):
        if value and _EU_REMOTE_STRICT_RE.search(value):
            return None, "eu"
    return None, None
