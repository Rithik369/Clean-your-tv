# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Build DNS blocklists for TV tracking, without ever blocking updates or core services.

The built-in list is small and compiled independently, with a source for every
entry. Larger maintained lists can be downloaded on request (HTTPS, certificate
checked, size capped, no redirects) or merged from a file; every entry from any
source is checked against the never-block list before it is written out.
"""

from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from cleantv import __version__

SRC_HAGEZI = "HaGeZi native tracker lists (github.com/hagezi/dns-blocklists)"
SRC_PERFLYST = "Perflyst Smart-TV list (github.com/Perflyst/PiHoleBlocklist)"
SRC_IMC_2024 = "Anselmi et al., ACR tracking in smart TVs, ACM IMC 2024 (arxiv.org/abs/2409.06203)"

BRANDS = ("samsung", "lg", "roku", "vizio", "amazon", "philips", "acr")
FORMATS = ("hosts", "domains", "adblock", "dnsmasq")
CORE = "core"
OPTIONAL = "optional"


@dataclass(frozen=True)
class BlockEntry:
    domain: str
    brands: Tuple[str, ...]
    purpose: str
    tier: str = CORE
    sources: Tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class KeepEntry:
    """A name that must keep resolving.

    ``with_subdomains`` also protects every name under it. Without it, only the
    name itself (and therefore its parents) is protected, so trackers that live
    under a shared vendor domain can still be blocked.
    """

    domain: str
    reason: str
    with_subdomains: bool = True


BLOCK: Tuple[BlockEntry, ...] = (
    # Samsung
    BlockEntry("samsungads.com", ("samsung",), "Samsung Ads advertising platform",
               sources=(SRC_HAGEZI, SRC_PERFLYST)),
    BlockEntry("samsungtvads.com", ("samsung",), "Samsung TV advertising", sources=(SRC_HAGEZI,)),
    BlockEntry("samsungacr.com", ("samsung",), "Samsung content recognition (ACR) logging and "
               "configuration", sources=(SRC_HAGEZI, SRC_PERFLYST, SRC_IMC_2024)),
    BlockEntry("samsungadhub.com", ("samsung",), "Samsung AdHub, the ad network of older Samsung "
               "TVs", sources=(SRC_PERFLYST,)),
    BlockEntry("syncplusconfig.s3.amazonaws.com", ("samsung",), "SyncPlus configuration used by "
               "2013-2015 Samsung TVs", sources=(SRC_PERFLYST,)),
    BlockEntry("log.internetat.tv", ("samsung",), "Logging for Samsung's older Internet@TV "
               "platform", sources=(SRC_PERFLYST,)),
    BlockEntry("acr-us-prd.samsungcloud.tv", ("samsung",), "Content-recognition fingerprints, US",
               sources=(SRC_HAGEZI, SRC_IMC_2024)),
    BlockEntry("acr-eu-prd.samsungcloud.tv", ("samsung",), "Content-recognition fingerprints, "
               "Europe", sources=(SRC_HAGEZI, SRC_IMC_2024)),
    BlockEntry("acr-in-prd.samsungcloud.tv", ("samsung",), "Content-recognition fingerprints, "
               "India", sources=(SRC_HAGEZI,)),
    BlockEntry("acr-au-prd.samsungcloud.tv", ("samsung",), "Content-recognition fingerprints, "
               "Australia", sources=(SRC_HAGEZI,)),
    BlockEntry("acr0.samsungcloudsolution.com", ("samsung",), "Content-recognition keep-alive",
               OPTIONAL, (SRC_HAGEZI,), "One list maintainer unblocked it after a user report; "
               "unblock it if anything misbehaves."),
    BlockEntry("devicelog.samsungcloudsolution.net", ("samsung",), "Device logging", OPTIONAL,
               (SRC_HAGEZI,)),
    BlockEntry("notice.samsungcloudsolution.com", ("samsung",), "Smart Hub notices and "
               "promotions", OPTIONAL, (SRC_PERFLYST,)),
    # LG
    BlockEntry("lgsmartad.com", ("lg",), "LG ads and ad information",
               sources=(SRC_HAGEZI, SRC_PERFLYST)),
    BlockEntry("lgads.tv", ("lg",), "LG Ad Solutions", sources=(SRC_HAGEZI,)),
    BlockEntry("ad.lgappstv.com", ("lg",), "Ads in the LG Content Store", sources=(SRC_PERFLYST,)),
    BlockEntry("ibis.lgappstv.com", ("lg",), "LG app analytics", sources=(SRC_PERFLYST,)),
    BlockEntry("yumenetworks.com", ("lg",), "Ad network used on LG TVs", sources=(SRC_PERFLYST,)),
    BlockEntry("smartclip.net", ("lg",), "TV ad network (LG and HbbTV channels)", OPTIONAL,
               (SRC_PERFLYST,), "Can stop some broadcasters' red-button (HbbTV) apps."),
    # Roku
    BlockEntry("ads.roku.com", ("roku",), "Roku ads", sources=(SRC_HAGEZI,)),
    BlockEntry("ravm.tv", ("roku",), "Roku ad measurement", sources=(SRC_HAGEZI, SRC_PERFLYST)),
    BlockEntry("acr.roku.com", ("roku",), "Roku content recognition", sources=(SRC_HAGEZI,)),
    BlockEntry("analytics.roku.com", ("roku",), "Roku analytics", sources=(SRC_HAGEZI,)),
    BlockEntry("adservices.roku.com", ("roku",), "Roku ad services", sources=(SRC_HAGEZI,)),
    BlockEntry("logs.roku.com", ("roku",), "Roku logging", OPTIONAL, (SRC_HAGEZI, SRC_PERFLYST),
               "Some users report a blank live TV guide while it is blocked."),
    # Vizio and other content-recognition vendors
    BlockEntry("tvinteractive.tv", ("vizio", "acr"), "Inscape content recognition (Vizio "
               "Viewing Data)", sources=(SRC_PERFLYST,)),
    BlockEntry("alphonso.tv", ("lg", "acr"), "Alphonso content recognition (LG Ad Solutions)",
               sources=(SRC_HAGEZI, SRC_PERFLYST, SRC_IMC_2024)),
    BlockEntry("api.cid.samba.tv", ("acr",), "Samba TV content recognition (Sony, TCL, Philips "
               "and others)", sources=(SRC_PERFLYST,)),
    BlockEntry("preferences.cid.samba.tv", ("acr",), "Samba TV content recognition settings",
               sources=(SRC_PERFLYST,)),
    BlockEntry("flingo.tv", ("acr",), "Flingo, Samba TV's earlier content-recognition service",
               sources=(SRC_PERFLYST,)),
    # Amazon and Philips
    BlockEntry("device-metrics-us.amazon.com", ("amazon",), "Fire TV usage metrics",
               sources=(SRC_PERFLYST,)),
    BlockEntry("ad.nettvservices.com", ("philips",), "Philips Smart TV ads",
               sources=(SRC_PERFLYST,)),
)

KEEP: Tuple[KeepEntry, ...] = (
    # Samsung: updates, clock, store and sign-in
    KeepEntry("samsungotn.net", "Samsung software updates"),
    KeepEntry("otn.samsungcloudcdn.com", "Samsung software updates"),
    KeepEntry("otnprd8.samsungcloudsolution.net", "Samsung software updates"),
    KeepEntry("otnprd9.samsungcloudsolution.net", "Samsung software updates"),
    KeepEntry("otnprd10.samsungcloudsolution.net", "Samsung software updates"),
    KeepEntry("otnprd11.samsungcloudsolution.net", "Samsung software updates"),
    KeepEntry("cdn.samsungcloudsolution.com", "Software update check on 2013-2014 Samsung TVs",
              with_subdomains=False),
    KeepEntry("time.samsungcloudsolution.com", "Clock; without it apps such as YouTube can fail"),
    KeepEntry("infolink.pavv.co.kr", "App store and sign-in on 2013-2014 Samsung TVs"),
    KeepEntry("auth.samsungosp.com", "Samsung account sign-in"),
    KeepEntry("osb-ussvc.samsungqbe.com", "Samsung TV Plus"),
    KeepEntry("multiscreen.samsung.com", "Samsung phone remote and casting"),
    KeepEntry("samsungcloudsolution.com", "Shared by many Samsung TV services", False),
    KeepEntry("samsungcloudsolution.net", "Shared by many Samsung TV services", False),
    KeepEntry("samsungcloudcdn.com", "Samsung content delivery", False),
    KeepEntry("samsungcloud.tv", "Samsung TV cloud services", False),
    KeepEntry("samsungqbe.com", "Samsung Smart Hub content", False),
    KeepEntry("samsungosp.com", "Samsung account services", False),
    KeepEntry("samsungelectronics.com", "Samsung services", False),
    KeepEntry("samsung.com", "Samsung", False),
    # LG
    KeepEntry("snu.lge.com", "LG software updates"),
    KeepEntry("su.lge.com", "LG software updates"),
    KeepEntry("nsu.lge.com", "LG software updates"),
    KeepEntry("ngfts.lge.com", "LG Content Store pictures"),
    KeepEntry("us.lgtvsdp.com", "LG clock and services", False),
    KeepEntry("lgtvsdp.com", "LG TV services and clock", False),
    KeepEntry("lgappstv.com", "LG Content Store", False),
    KeepEntry("lgtvcommon.com", "LG TV services", False),
    KeepEntry("lge.com", "LG", False),
    # Roku, Vizio, Philips, Amazon
    KeepEntry("roku.com", "Roku services", False),
    KeepEntry("api.vizio.com", "Vizio SmartCast features"),
    KeepEntry("images.vizio.com", "Vizio SmartCast features"),
    KeepEntry("vizio.com", "Vizio", False),
    KeepEntry("deviceportal.nettvservices.com", "Philips apps"),
    KeepEntry("nettvservices.com", "Philips Smart TV services", False),
    KeepEntry("amazon.com", "Amazon", False),
    KeepEntry("amazonaws.com", "Hosting used by countless services", False),
    KeepEntry("s3.amazonaws.com", "Hosting used by countless services", False),
    # Android TV, Google TV and Fire TV
    KeepEntry("connectivitycheck.gstatic.com", "Android network check: without it the TV "
              "reports 'no internet'"),
    KeepEntry("clients3.google.com", "Android network check"),
    KeepEntry("android.clients.google.com", "Google Play downloads and updates"),
    KeepEntry("play.googleapis.com", "Google Play services and updates"),
    KeepEntry("google.com", "Google", False),
    KeepEntry("googleapis.com", "Google services", False),
    KeepEntry("gstatic.com", "Google services", False),
)

_FETCH_BASE = "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/"
FETCH_SOURCES: Dict[str, str] = {
    "hagezi-samsung": _FETCH_BASE + "native.samsung-onlydomains.txt",
    "hagezi-lg": _FETCH_BASE + "native.lgwebos-onlydomains.txt",
    "hagezi-roku": _FETCH_BASE + "native.roku-onlydomains.txt",
    "hagezi-amazon": _FETCH_BASE + "native.amazon-onlydomains.txt",
    "hagezi-xiaomi": _FETCH_BASE + "native.xiaomi-onlydomains.txt",
    "perflyst-smarttv": "https://raw.githubusercontent.com/Perflyst/PiHoleBlocklist/master/SmartTV.txt",
}
ALLOWED_FETCH_HOSTS = frozenset({"raw.githubusercontent.com"})
MAX_FETCH_BYTES = 8 * 1024 * 1024

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_HOSTS_ADDRESSES = frozenset({"0.0.0.0", "127.0.0.1", "::", "::0", "::1"})
# Element-hiding and scriptlet rules ("site.com##.banner") are for browsers, not DNS.
_COSMETIC = re.compile(r"#[@?$%]?#|#@\$#|#@%#")
_TRAILING_COMMENT = re.compile(r"\s+#.*$")


def normalize_domain(value: str) -> str:
    """Return a lower-case domain name, or raise ValueError."""
    name = value.strip().lower().rstrip(".")
    if name.startswith("*."):
        name = name[2:]
    labels = name.split(".")
    if len(name) > 253 or len(labels) < 2 or not all(_LABEL.fullmatch(label) for label in labels):
        raise ValueError(f"{value!r} is not a valid domain name")
    if labels[-1].isdigit():
        raise ValueError(f"{value!r} is an IP address, not a domain name")
    return name


def _same_or_under(name: str, parent: str) -> bool:
    return name == parent or name.endswith("." + parent)


def keep_conflict(domain: str, keeps: Iterable[KeepEntry]) -> Optional[KeepEntry]:
    """Return the protected name that blocking ``domain`` would break, if any.

    Blocklists match subdomains, so blocking a parent of a protected name breaks it.
    """
    for keep in keeps:
        if _same_or_under(keep.domain, domain):
            return keep
        if keep.with_subdomains and _same_or_under(domain, keep.domain):
            return keep
    return None


@dataclass
class BuildResult:
    domains: List[str]
    dropped: List[Tuple[str, str]] = field(default_factory=list)
    keeps: List[KeepEntry] = field(default_factory=list)
    brands: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)


def build(
    brands: Sequence[str],
    include_optional: bool = False,
    extra: Sequence[str] = (),
    extra_keep: Sequence[str] = (),
    merged: Sequence[str] = (),
    sources: Sequence[str] = (),
) -> BuildResult:
    for brand in brands:
        if brand not in BRANDS:
            raise ValueError(f"unknown brand {brand!r}; choose from {', '.join(BRANDS)}")
    keeps = list(KEEP) + [KeepEntry(normalize_domain(d), "kept with --keep") for d in extra_keep]
    candidates: List[str] = [
        entry.domain
        for entry in BLOCK
        if set(entry.brands) & set(brands) and (include_optional or entry.tier == CORE)
    ]
    candidates.extend(normalize_domain(d) for d in extra)
    candidates.extend(merged)

    result = BuildResult(domains=[], keeps=keeps, brands=list(brands), sources=list(sources))
    seen = set()
    for domain in candidates:
        if domain in seen:
            continue
        seen.add(domain)
        conflict = keep_conflict(domain, keeps)
        if conflict:
            result.dropped.append((domain, f"would block {conflict.domain} ({conflict.reason})"))
            continue
        result.domains.append(domain)
    result.domains.sort(key=lambda d: tuple(reversed(d.split("."))))
    return result


def render(result: BuildResult, fmt: str, now: Optional[datetime] = None) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    mark = "!" if fmt == "adblock" else "#"
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"{mark} Clean-your-tv DNS blocklist ({fmt} format)",
        f"{mark} Generated by cleantv {__version__} on {stamp}",
        f"{mark} Brands: {', '.join(result.brands) or 'none'}; entries: {len(result.domains)}",
        f"{mark} Update, clock and sign-in servers are never blocked "
        f"({len(result.keeps)} protected names checked).",
    ]
    for source in result.sources:
        lines.append(f"{mark} Includes entries from {source} (see that project for its license)")
    if result.dropped:
        lines.append(f"{mark} Left out {len(result.dropped)} entries that would break updates or "
                     "core services.")
    lines.append(f"{mark} https://github.com/Rithik369/Clean-your-tv")
    lines.append("")
    if fmt == "hosts":
        lines.extend(f"0.0.0.0 {d}" for d in result.domains)
    elif fmt == "domains":
        lines.extend(result.domains)
    elif fmt == "dnsmasq":
        # An empty address answers NXDOMAIN for the name and everything under it.
        lines.extend(f"address=/{d}/" for d in result.domains)
    else:
        lines.extend(f"||{d}^" for d in result.domains)
        allowed = sorted(k.domain for k in result.keeps if k.with_subdomains)
        if allowed:
            lines.append("")
            lines.append("! Never block these, even if another list does:")
            lines.extend(f"@@||{d}^" for d in allowed)
    return "\n".join(lines) + "\n"


def parse_list(text: str) -> Tuple[List[str], int]:
    """Read hosts, plain-domain, adblock (||name^) or dnsmasq lines.

    Returns the domains found and the number of lines that were skipped because
    they were not a plain block rule for a valid domain.
    """
    found: List[str] = []
    skipped = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!", "[")):
            continue
        if _COSMETIC.search(line):
            skipped += 1
            continue
        line = _TRAILING_COMMENT.sub("", line)
        names: List[str] = []
        if line.startswith("@@"):
            skipped += 1
            continue
        if line.startswith("||"):
            body = line[2:]
            end = len(body)
            for stop in ("^", "$"):
                if stop in body:
                    end = min(end, body.index(stop))
            names = [body[:end]]
        elif line.startswith(("address=/", "local=/", "server=/")):
            names = [line.split("/")[1]]
        else:
            parts = line.split()
            if parts[0] in _HOSTS_ADDRESSES:
                names = parts[1:]
            elif len(parts) == 1:
                names = parts
        if not names:
            skipped += 1
            continue
        for name in names:
            try:
                found.append(normalize_domain(name))
            except ValueError:
                skipped += 1
    unique = list(dict.fromkeys(found))
    return unique, skipped


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"refusing redirect to {newurl}",
                                     headers, fp)


def fetch_list(name: str, opener=None, timeout: float = 20.0) -> str:
    """Download one of the named lists over HTTPS with certificate verification."""
    if name not in FETCH_SOURCES:
        raise ValueError(f"unknown list {name!r}; choose from {', '.join(sorted(FETCH_SOURCES))}")
    url = FETCH_SOURCES[name]
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_FETCH_HOSTS:
        raise ValueError(f"refusing to download from {url}")
    if opener is None:
        context = ssl.create_default_context()  # checks the certificate chain and host name
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=context), _RefuseRedirects()
        )
    request = urllib.request.Request(url, headers={"User-Agent": f"cleantv/{__version__}"})
    with opener.open(request, timeout=timeout) as response:
        data = response.read(MAX_FETCH_BYTES + 1)
    if len(data) > MAX_FETCH_BYTES:
        raise ValueError(f"{url} is larger than {MAX_FETCH_BYTES // (1024 * 1024)} MB; refusing it")
    return data.decode("utf-8", errors="replace")
