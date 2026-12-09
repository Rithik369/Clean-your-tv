# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Decode TV model numbers into brand, year, size, market and software platform.

The decoders cover the naming schemes Samsung, LG and Sony have printed on the
back label and in their own product listings. When a letter can mean two years,
both are returned instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

YearsT = Tuple[int, ...]


@dataclass
class TVInfo:
    model: str
    brand: Optional[str] = None
    years: YearsT = ()
    size_inches: Optional[int] = None
    panel: Optional[str] = None
    market: Optional[str] = None
    country: Optional[str] = None
    series: Optional[str] = None
    platform: Optional[str] = None
    guide: Optional[str] = None
    confidence: str = "low"
    notes: List[str] = field(default_factory=list)

    @property
    def size_cm(self) -> Optional[int]:
        return round(self.size_inches * 2.54) if self.size_inches else None

    @property
    def year_text(self) -> str:
        return " or ".join(str(y) for y in self.years) if self.years else "unknown year"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["years"] = list(self.years)
        data["size_cm"] = self.size_cm
        return data

    def summary(self) -> str:
        if not self.brand:
            return f"{self.model}: model number not recognised."
        parts = [f"{self.year_text} model"]
        if self.size_inches:
            parts.append(f"{self.size_inches} in ({self.size_cm} cm)")
        if self.panel:
            parts.append(self.panel)
        if self.series:
            parts.append(self.series)
        where = self.country or self.market
        if where:
            parts.append(f"sold in {where}")
        text = f"{self.brand} {self.model}: " + ", ".join(parts) + "."
        if self.platform:
            text += f" Platform: {self.platform}."
        return text


def normalize(model: str) -> str:
    return re.sub(r"[\s\-./_]", "", model).upper()


# --- Samsung -----------------------------------------------------------------

_SAMSUNG_PANEL = {"U": "LED-backlit LCD", "L": "LCD", "P": "Plasma", "Q": "QLED"}
_SAMSUNG_MARKET = {"N": "the Americas", "E": "Europe", "A": "Asia, Oceania, Middle East or Africa"}
_SAMSUNG_COUNTRY = {
    "XZA": "the United States",
    "XZC": "Canada",
    "XXU": "the United Kingdom",
    "XZG": "Germany",
    "XXL": "India",
    "LXL": "India",
    "XRU": "Russia",
}
_SAMSUNG_CLASSIC_YEAR = {
    "A": 2008, "B": 2009, "C": 2010, "D": 2011, "E": 2012, "F": 2013, "H": 2014,
    "J": 2015, "K": 2016, "M": 2017, "N": 2018, "R": 2019, "T": 2020,
}
# Crystal UHD names reuse A-D followed by "U" (AU8000 = 2021).
_SAMSUNG_CRYSTAL_YEAR = {"A": 2021, "B": 2022, "C": 2023, "D": 2024}
_SAMSUNG_SUFFIX_YEAR = {
    "N": 2018, "R": 2019, "T": 2020, "A": 2021, "B": 2022, "C": 2023, "D": 2024, "F": 2025,
}
_SAMSUNG_CLASSIC = re.compile(
    r"^(?P<panel>[ULP])(?P<market>[ANE])(?P<size>\d{2,3})(?P<year>[ABCDEFHJKMNRT])"
    r"(?P<sub>[A-Z]{0,3})(?P<num>\d{2,4})(?P<suffix>[A-Z0-9]*)$"
)
_SAMSUNG_MODERN = re.compile(
    r"^(?P<panel>[QU])(?P<market>[ANE])(?P<size>\d{2,3})(?P<line>QN|Q|LS|U)"
    r"(?P<num>\d{1,4})(?P<code>[A-Z]{1,2})(?P<suffix>[A-Z0-9]*)$"
)


def _samsung_platform(year: int) -> Tuple[str, str]:
    if year <= 2010:
        return "Samsung TV from before Smart Hub", "generic"
    if year <= 2014:
        return "Samsung Smart TV, pre-Tizen platform (Orsay)", "samsung-orsay"
    if year <= 2018:
        return "Samsung Tizen (2015-2018 menus)", "samsung-tizen-2015"
    if year <= 2021:
        return "Samsung Tizen (2019-2021 menus)", "samsung-tizen-2019"
    return "Samsung Tizen (2022 and later menus)", "samsung-tizen-2022"


def _samsung(model: str) -> Optional[TVInfo]:
    info = TVInfo(model=model, brand="Samsung")
    match = _SAMSUNG_CLASSIC.match(model)
    if match:
        letter, sub, num = match["year"], match["sub"], match["num"]
        if letter in _SAMSUNG_CRYSTAL_YEAR and sub.startswith("U"):
            info.years = (_SAMSUNG_CRYSTAL_YEAR[letter],)
        else:
            info.years = (_SAMSUNG_CLASSIC_YEAR[letter],)
        info.series = f"Series {num[0]} ({letter}{sub}{num})" if len(num) == 4 else f"{letter}{sub}{num}"
    else:
        match = _SAMSUNG_MODERN.match(model)
        if not match:
            return None
        line, num, code = match["line"], match["num"], match["code"]
        info.years = _samsung_modern_years(line, num, code)
        if not info.years:
            return None
        info.series = "The Frame" if line == "LS" and num in ("03", "003") else f"{line}{num}"
        if len(info.years) > 1:
            info.notes.append(
                "This name was used in more than one year. Check the year on the back label "
                "or in the TV's About screen."
            )
    info.size_inches = int(match["size"])
    info.panel = _SAMSUNG_PANEL.get(match["panel"])
    info.market = _SAMSUNG_MARKET.get(match["market"])
    suffix = match["suffix"]
    for code, country in _SAMSUNG_COUNTRY.items():
        if suffix.endswith(code):
            info.country = country
            break
    info.platform, info.guide = _samsung_platform(info.years[0])
    for other in info.years[1:]:
        platform, guide = _samsung_platform(other)
        if guide != info.guide:
            info.notes.append(f"If your TV is from {other}, use 'cleantv guide --platform {guide}'.")
    info.confidence = "high" if len(info.years) == 1 else "medium"
    if info.years[-1] <= 2014:
        info.notes.append(
            "TVs from this generation no longer receive software updates. Treat the TV as "
            "unpatched: keep it on a guest network, or offline if you use an external "
            "streaming box."
        )
    return info


def _samsung_modern_years(line: str, num: str, code: str) -> YearsT:
    if line == "LS" and len(num) == 3:
        return (2017,)
    if line == "Q" and len(num) == 1:
        # 2017-2018 QLED names used F/C for flat/curved before the year letter existed.
        if code in ("FN", "CN"):
            return (2018,)
        if code[0] == "C":
            return (2017,)
        if code[0] == "F":
            return (2017, 2025)
    year = _SAMSUNG_SUFFIX_YEAR.get(code[0])
    return (year,) if year else ()


# --- LG ----------------------------------------------------------------------

_LG_OLED = re.compile(r"^OLED(?P<size>\d{2,3})(?P<series>[A-Z])(?P<year>[0-9X])(?P<suffix>[A-Z0-9]*)$")
# The digit repeats every ten years: B6/C6 were 2016 models and 2026 models reuse 6.
_LG_OLED_YEAR: Dict[str, YearsT] = {
    "6": (2016, 2026), "7": (2017,), "8": (2018,), "9": (2019,), "X": (2020,),
    "1": (2021,), "2": (2022,), "3": (2023,), "4": (2024,), "5": (2025,),
}
_LG_NANO = re.compile(r"^(?P<size>\d{2,3})NANO(?P<num>\d{2,3})(?P<kind>[A-Z])(?P<year>[A-Z])(?P<suffix>[A-Z0-9]*)$")
_LG_NANO_YEAR = {"N": 2020, "P": 2021, "Q": 2022, "R": 2023}
_LG_LED = re.compile(r"^(?P<size>\d{2,3})(?P<kind>[LUS])(?P<year>[A-Z])(?P<num>\d{3,4})(?P<suffix>[A-Z0-9]*)$")
_LG_LED_YEARS: Dict[str, Dict[str, YearsT]] = {
    "U": {"B": (2014,), "F": (2015,), "H": (2016,), "J": (2017,), "K": (2018,), "M": (2019,),
          "N": (2020,), "P": (2021,), "Q": (2022,), "R": (2023,), "T": (2024,)},
    "S": {"J": (2017,), "K": (2018,), "M": (2019,)},
    "L": {"V": (2011,), "W": (2011,), "M": (2012, 2019), "A": (2013,), "N": (2013, 2020),
          "B": (2014,), "F": (2015,), "H": (2016,), "J": (2017,), "K": (2018,), "Q": (2022,)},
}
_WEBOS = {
    2014: "webOS 1", 2015: "webOS 2", 2016: "webOS 3", 2017: "webOS 3.5", 2018: "webOS 4",
    2019: "webOS 4.5", 2020: "webOS 5", 2021: "webOS 6", 2022: "webOS 22", 2023: "webOS 23",
    2024: "webOS 24", 2025: "webOS 25",
}


def _lg(model: str) -> Optional[TVInfo]:
    info = TVInfo(model=model, brand="LG")
    match = _LG_OLED.match(model)
    if match:
        years = _LG_OLED_YEAR.get(match["year"])
        if not years:
            return None
        info.years = years
        info.panel = "OLED"
        info.series = f"OLED {match['series']}{match['year']}"
    else:
        match = _LG_NANO.match(model)
        if match:
            year = _LG_NANO_YEAR.get(match["year"])
            if not year:
                return None
            info.years = (year,)
            info.panel = "NanoCell LCD"
            info.series = f"NANO{match['num']}"
        else:
            match = _LG_LED.match(model)
            if not match:
                return None
            years = _LG_LED_YEARS[match["kind"]].get(match["year"])
            if not years:
                return None
            info.years = years
            info.panel = "LCD"
            info.series = f"{match['kind']}{match['year']}{match['num']}"
    info.size_inches = int(match["size"])
    first, last = info.years[0], info.years[-1]
    if last >= 2014:
        info.platform = f"LG {_WEBOS.get(last, 'webOS')} (smart models)"
        info.guide = "lg-webos"
        if first < 2014:
            info.notes.append(
                f"If your TV is from {first}, it runs LG NetCast instead: use "
                "'cleantv guide --platform generic'."
            )
    else:
        info.platform = "LG NetCast or non-smart TV"
        info.guide = "generic"
    info.confidence = "high" if len(info.years) == 1 else "medium"
    if len(info.years) > 1:
        info.notes.append(
            "LG used this letter in two different years. Check the year on the back label."
        )
    return info


# --- Sony --------------------------------------------------------------------

_SONY = re.compile(r"^(?P<prefix>KDL|KD|XBR|XR|K)(?P<size>\d{2,3})(?P<model>[A-Z][A-Z0-9]*)$")
_SONY_MODEL = re.compile(r"^(?P<series>[A-Z]{1,2})(?P<digits>\d{1,4})(?P<year>[A-L])?(?P<rest>[A-Z0-9]*)$")
_SONY_YEAR = {
    "A": 2013, "B": 2014, "C": 2015, "D": 2016, "E": 2017, "F": 2018,
    "G": 2019, "H": 2020, "J": 2021, "K": 2022, "L": 2023,
}


def _sony(model: str) -> Optional[TVInfo]:
    match = _SONY.match(model)
    if not match:
        return None
    info = TVInfo(model=model, brand="Sony", size_inches=int(match["size"]))
    if match["prefix"] == "K":
        info.years = (2024, 2025)
        info.notes.append("The 'K-' prefix is Sony's naming from 2024 on.")
    else:
        detail = _SONY_MODEL.match(match["model"])
        if not detail:
            return None
        letter = detail["year"]
        if not letter and len(detail["series"]) == 2:
            letter = detail["series"][1]  # European names such as XH9505 carry the year here
        year = _SONY_YEAR.get(letter or "")
        if not year:
            return None
        info.years = (year,)
    info.series = match["model"]
    first = info.years[0]
    if first <= 2014:
        info.platform, info.guide = "Sony smart TV (Linux-based, not Android)", "generic"
    elif first <= 2020:
        info.platform, info.guide = "Android TV", "android-tv"
        info.notes.append("A few entry-level Sony models from these years use Sony's own Linux "
                          "platform instead of Android TV.")
    else:
        info.platform, info.guide = "Google TV", "google-tv"
    info.confidence = "high" if len(info.years) == 1 else "medium"
    return info


# --- Toshiba Fire TV -----------------------------------------------------------

# Toshiba's Fire TV Edition sets end in U plus the model year, e.g. 43LF421U21.
_TOSHIBA_FIRE = re.compile(r"^(?P<size>\d{2,3})(?P<line>L[FX])(?P<num>\d{3})U(?P<year>\d{2})$")


def _toshiba(model: str) -> Optional[TVInfo]:
    match = _TOSHIBA_FIRE.match(model)
    if not match:
        return None
    return TVInfo(
        model=model,
        brand="Toshiba",
        years=(2000 + int(match["year"]),),
        size_inches=int(match["size"]),
        panel="LCD",
        series=f"{match['line']}{match['num']}",
        platform="Fire TV Edition",
        guide="fire-tv",
        confidence="high",
    )


_DECODERS: Dict[str, Callable[[str], Optional[TVInfo]]] = {
    "samsung": _samsung,
    "toshiba": _toshiba,
    "lg": _lg,
    "sony": _sony,
}

# Brands without a decoder, mapped to the guide that fits all their smart models.
BRAND_GUIDES: Dict[str, Optional[str]] = {
    "samsung": None,
    "lg": "lg-webos",
    "sony": None,
    "roku": "roku",
    "vizio": "vizio",
    "amazon": "fire-tv",
    "fire": "fire-tv",
    "google": "google-tv",
    "philips": None,
    "tcl": None,
    "hisense": None,
    "xiaomi": "android-tv",
    "nvidia": "android-tv",
}


def identify(model: str, brand: Optional[str] = None) -> TVInfo:
    """Decode ``model``. ``brand`` limits decoding to one brand when given."""
    cleaned = model.strip()
    norm = normalize(cleaned)
    if not norm:
        raise ValueError("Enter a model number, for example UA32H4500FUXXL.")
    wanted = brand.strip().lower() if brand else None
    for name, decoder in _DECODERS.items():
        if wanted and name != wanted:
            continue
        info = decoder(norm)
        if info:
            info.model = cleaned.upper()
            return info
    info = TVInfo(model=cleaned.upper())
    if wanted:
        info.brand = wanted.capitalize() if wanted not in ("lg", "tcl") else wanted.upper()
        info.guide = BRAND_GUIDES.get(wanted)
    info.notes.append(
        "Model number format not recognised. Choose a guide for your TV's software with "
        "'cleantv guide --platform <name>' (run 'cleantv guide --list' to see them)."
    )
    return info
