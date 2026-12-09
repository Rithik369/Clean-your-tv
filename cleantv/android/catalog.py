# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""What is known about common TV packages, and how unknown ones are classified.

The catalog only lists packages whose purpose is well documented. Anything else is
classified from words in its name, marked as a guess, and never chosen by the
'safe' profile.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

LOW = "low"
MEDIUM = "medium"


@dataclass(frozen=True)
class Known:
    package: str
    label: str
    category: str
    risk: str
    effect: str
    safe_default: bool = False
    guessed: bool = False


_ENTRIES: Tuple[Known, ...] = (
    Known("com.google.android.tvrecommendations", "Android TV recommendations service",
          "recommendations", LOW,
          "Suggested-content rows on the classic Android TV home screen disappear.", True),
    Known("com.google.android.feedback", "Google Feedback", "telemetry", LOW,
          "The 'send feedback' screen stops working.", True),
    Known("com.google.android.music", "Google Play Music (discontinued)", "app", LOW,
          "Nothing you can still use: the service was shut down.", True),
    Known("com.google.android.play.games", "Google Play Games", "app", LOW,
          "Games that sign in with Play Games lose achievements and cloud saves."),
    Known("com.google.android.videos", "Google Play Movies & TV", "app", MEDIUM,
          "Purchases from Google Play Movies can't be played; on Google TV the Shop tab may "
          "stop working."),
    Known("com.google.android.youtube.tv", "YouTube", "app", LOW, "YouTube is gone until you "
          "enable it again."),
    Known("com.google.android.youtube.tvmusic", "YouTube Music", "app", LOW,
          "YouTube Music is gone until you enable it again."),
    Known("com.google.android.katniss", "Google app for Android TV (voice search, Assistant)",
          "assistant", MEDIUM, "Voice search and Google Assistant stop working."),
    Known("com.google.android.apps.mediashell", "Chromecast built-in", "casting", MEDIUM,
          "Casting from phones and laptops stops working."),
    Known("com.google.android.tv.remote.service", "Android TV Remote Service", "remote", MEDIUM,
          "The Google TV phone remote stops working."),
    Known("com.google.android.backdrop", "Backdrop screensaver", "screensaver", LOW,
          "The photo screensaver is replaced by the plain one."),
    Known("com.google.android.apps.tv.dreamx", "Google TV ambient mode", "screensaver", LOW,
          "The ambient-mode screensaver is replaced by the plain one."),
)

CATALOG: Dict[str, Known] = {entry.package: entry for entry in _ENTRIES}

# (category, words); a name matches when one of its dot/underscore-separated
# tokens equals or starts with a word.
_HEURISTICS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("content recognition", ("acr", "samba", "alphonso", "inscape", "viewinginfo")),
    ("ads", ("ad", "ads", "advert", "adservice", "adsdk", "admob", "promo", "sponsor")),
    ("telemetry", ("analytics", "telemetry", "tracking", "tracker", "statistic", "feedback",
                   "crashreport", "bugreport", "logcollect", "logupload", "datacollect")),
    ("recommendations", ("recommend", "suggest")),
    ("store demo", ("demo", "retaildemo", "storemode", "shopmode", "instore")),
)
_EXACT_ONLY = {"ad", "acr"}  # too short to match as a prefix ("acrobat", "address")


def classify(package: str) -> Optional[Known]:
    """Describe ``package`` from the catalog, or guess from its name, or return None."""
    if package in CATALOG:
        return CATALOG[package]
    tokens = [t for t in re.split(r"[._]", package.lower()) if t]
    for category, words in _HEURISTICS:
        for word in words:
            for token in tokens:
                if token == word or (word not in _EXACT_ONLY and token.startswith(word)):
                    return Known(
                        package=package,
                        label=f"looks like {category} ('{token}' in its name)",
                        category=category,
                        risk=MEDIUM,
                        effect="Unknown: this is a guess from the package name. Check what it "
                               "does before disabling it.",
                        guessed=True,
                    )
    return None
