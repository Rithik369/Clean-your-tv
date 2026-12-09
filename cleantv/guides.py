# Copyright (c) 2026 Rithik
# SPDX-License-Identifier: MIT
"""Step-by-step privacy guides, done with the TV remote.

Every step says where to go, what to change, why, and how to undo it. Steps whose
menu names move between models are flagged, so nobody is told a path is exact when
it is only typical. All text is plain ASCII so it prints on any console.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

from cleantv.identify import TVInfo

SRC_SAMSUNG_HUB_RESET = (
    "https://www.samsung.com/ae/support/tv-audio-video/reset-the-smart-hub-on-a-samsung-tv/"
)
SRC_GADGETHACKS_2015 = (
    "https://cord-cutters.gadgethacks.com/how-to/"
    "disable-interactive-pop-up-ads-your-samsung-smart-tv-0160534/"
)
SRC_RECLAIM = "https://reclaimthenet.org/turn-off-samsung-smart-tv-tracking"
SRC_CONSUMER_REPORTS = (
    "https://www.consumerreports.org/electronics/privacy/"
    "how-to-turn-off-smart-tv-snooping-features-a4840102036/"
)
SRC_IMC_2024 = "https://arxiv.org/abs/2409.06203"
SRC_GOOGLE_BASIC_TV = "https://support.google.com/googletv/answer/10408998"
SRC_FTC_VIZIO = (
    "https://www.ftc.gov/news-events/news/press-releases/2017/02/"
    "vizio-pay-22-million-ftc-state-new-jersey-settle-charges-it-collected-viewing-histories-11-million"
)
SRC_NSA_HOME_NETWORK = (
    "https://media.defense.gov/2023/Feb/22/2003165170/-1/-1/0/"
    "CSI_BEST_PRACTICS_FOR_SECURING_YOUR_HOME_NETWORK.PDF"
)


@dataclass(frozen=True)
class Step:
    title: str
    path: Tuple[str, ...]
    actions: Tuple[str, ...]
    why: str
    undo: str
    varies: bool = False
    note: str = ""
    sources: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Guide:
    id: str
    title: str
    applies_to: str
    intro: str
    steps: Tuple[Step, ...]
    dns_brand: str = "all"


def _android_debloat_step(build_path: Tuple[str, ...], extra_note: str = "") -> Step:
    return Step(
        title="Optional: switch off preinstalled bloat from a computer",
        path=build_path,
        actions=(
            "Press the build entry seven times to unlock Developer options, then turn on "
            "USB debugging (and Network debugging if it is listed).",
            "On your computer run 'cleantv android connect <tv-ip>', then 'cleantv android "
            "scan' and 'cleantv android plan --out plan.json'.",
            "Read the plan, then run 'cleantv android apply plan.json'. It saves a backup "
            "first and switches debugging off again at the end.",
            "Finally, choose 'Revoke USB debugging authorizations' in Developer options so the "
            "TV forgets your computer's key.",
        ),
        why="Disables preinstalled ad, tracking and recommendation apps without uninstalling "
            "anything. Update, security and system apps are refused.",
        undo="Turn debugging on again and run 'cleantv android restore <backup file>'.",
        varies=True,
        note=extra_note,
    )


_VENDOR_ACR_STEP = Step(
    title="Switch off the TV maker's own viewing-data service",
    path=("Settings", "Apps"),
    actions=(
        "Look for content-recognition services such as Samba TV or a 'viewing information' "
        "app from the TV maker.",
        "Open it and switch the service off, or disable the app.",
    ),
    why="Several Android TV makers add their own content recognition on top of Google's settings.",
    undo="Enable the app or service again.",
    varies=True,
    sources=(SRC_IMC_2024,),
)

NETWORK_STEPS: Tuple[Step, ...] = (
    Step(
        title="Put the TV on a guest or IoT network",
        path=("Your router's app or admin page",),
        actions=(
            "Turn on the guest (or IoT) Wi-Fi network.",
            "On the TV, forget your main Wi-Fi and join the guest network instead.",
            "Casting from a phone may then need the phone on the guest network as well.",
        ),
        why="A TV that misbehaves, or no longer gets security fixes, can't reach your laptop "
            "and phone from there.",
        undo="Join the TV to your main Wi-Fi again.",
        sources=(SRC_NSA_HOME_NETWORK,),
    ),
    Step(
        title="Block TV trackers with DNS",
        path=("Your computer",),
        actions=(
            "Run 'cleantv dns --brand {brand} --out tv-blocklist.txt'.",
            "Load the file into Pi-hole, AdGuard Home or your router's blocklist.",
            "Update and clock servers are never included, so the TV keeps working and "
            "keeps getting fixes.",
        ),
        why="Stops tracking that the TV's own settings don't cover.",
        undo="Remove the list from your blocker.",
    ),
    Step(
        title="Check what the TV exposes on your network",
        path=("Your computer",),
        actions=(
            "Find the TV's IP address in its network status screen, or run 'cleantv discover'.",
            "Run 'cleantv exposure <tv-ip>' and follow the advice for any open port.",
        ),
        why="Shows remote-control and debugging services that other devices on your network "
            "can reach.",
        undo="Nothing to undo: the check changes nothing on the TV.",
    ),
)

GUIDES: Dict[str, Guide] = {}


def _register(guide: Guide) -> None:
    GUIDES[guide.id] = guide


_register(Guide(
    id="samsung-orsay",
    title="Samsung Smart TV 2011-2014 (before Tizen): privacy clean-up with the remote",
    applies_to="Samsung Smart TVs from 2011 to 2014 (model letters D, E, F and H), "
               "for example UA32H4500",
    intro="These TVs run Samsung's platform from before Tizen. There is no developer "
          "bridge, so nothing can be removed from a computer: every step is done with the "
          "remote, and each one can be undone. Menu names are from 2014 (H) models; on other "
          "years the same items may sit under 'Smart Hub' instead of 'Smart Features'. The "
          "TV's own manual (MENU > Support > e-Manual) shows the exact path for your set.",
    dns_brand="samsung",
    steps=(
        Step(
            title="Check for a final software update",
            path=("MENU", "Support", "Software Update", "Update now"),
            actions=(
                "Select Update now and let the TV install anything it finds.",
                "If it reports that the software is up to date, move on.",
            ),
            why="Installs the last firmware Samsung released for your TV, with its last "
                "security fixes.",
            undo="Not needed.",
            varies=True,
        ),
        Step(
            title="Withdraw consent for viewing data and marketing",
            path=("MENU", "Smart Features", "Terms & Policy"),
            actions=(
                "Open each optional notice, for example 'SyncPlus and Marketing', "
                "'Interest-Based Advertising' or a Yahoo privacy notice. The list differs "
                "by region.",
                "In each optional notice, untick 'I agree' (or 'I consent') and confirm.",
                "Keep the main Smart Hub Terms & Conditions and Privacy Policy if you still "
                "use apps: declining those switches most smart features off.",
            ),
            why="'SyncPlus and Marketing' is the older name of Samsung's viewing-information "
                "service, which can recognise what is on screen and use it for advertising.",
            undo="Open the same notice and tick 'I agree' again.",
            sources=(SRC_GADGETHACKS_2015, SRC_RECLAIM),
        ),
        Step(
            title="Switch off pop-up apps and notifications",
            path=("MENU", "Smart Features", "Apps Settings"),
            actions=(
                "Set Auto Ticker to Off.",
                "Turn push notifications off.",
                "Turn SyncPlus off if it is listed here.",
            ),
            why="Stops apps drawing tickers, offers and interactive ads over live TV.",
            undo="Switch the same options back on.",
            varies=True,
            sources=(SRC_GADGETHACKS_2015,),
        ),
        Step(
            title="Delete apps you never use",
            path=("SMART HUB button", "Apps"),
            actions=(
                "Highlight an app you don't use, open its options (hold the Enter button or "
                "press TOOLS) and choose Delete.",
                "Apps that came with the TV often can't be deleted on this generation; that "
                "is expected.",
            ),
            why="Fewer apps means fewer services contacting the internet in the background.",
            undo="Reinstall the app from Samsung Apps.",
            varies=True,
        ),
        Step(
            title="Sign out of the Samsung account if you don't need it",
            path=("MENU", "Smart Features", "Samsung Account"),
            actions=("Choose Log Out, or remove the account from the TV.",),
            why="Without an account, less of your viewing is tied to your identity.",
            undo="Sign in again from the same menu.",
            varies=True,
        ),
        Step(
            title="Remove devices you don't recognise",
            path=("MENU", "Network"),
            actions=(
                "Open the list of devices allowed to control or share with the TV (often "
                "'Multimedia Device Settings' or 'AllShare Settings').",
                "Deny or delete phones and computers you don't recognise, and turn off "
                "sharing you never use.",
            ),
            why="Allowed devices can send remote-control commands and media to the TV over "
                "your network.",
            undo="Allow the device again the next time it asks.",
            varies=True,
        ),
        Step(
            title="Optional deep clean: reset Smart Hub",
            path=("MENU", "Smart Features", "Smart Hub Reset"),
            actions=(
                "Enter the PIN (0000 unless you changed it) and confirm.",
                "When Smart Hub asks again, accept only the terms you want.",
            ),
            why="Removes downloaded apps, Samsung accounts and Smart Hub settings in one go.",
            undo="Not reversible: reinstall apps and sign in again.",
            note="A full factory reset (MENU > Support > Self Diagnosis > Reset) also erases "
                 "channels and picture settings; keep it for selling the TV.",
            sources=(SRC_SAMSUNG_HUB_RESET,),
        ),
        Step(
            title="Most private option: keep the TV offline",
            path=("MENU", "Network", "Network Settings"),
            actions=(
                "If you watch through a set-top box, a streaming stick or an antenna, "
                "disconnect the TV from Wi-Fi (or unplug its network cable).",
                "Use a streaming stick that still gets updates for apps. 'cleantv android' "
                "can debloat Android TV, Google TV and Fire TV sticks.",
            ),
            why="An offline TV can't send viewing data, and a TV from 2011-2014 no longer "
                "gets security fixes.",
            undo="Reconnect in Network Settings.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="samsung-tizen-2015",
    title="Samsung Tizen TV 2015-2018: privacy clean-up with the remote",
    applies_to="Samsung TVs from 2015 to 2018 (model letters J, K, M and N)",
    intro="2015 (J) models reach these settings through MENU > Smart Hub; 2016-2018 models "
          "through Settings (Home > Settings). Each step can be undone.",
    dns_brand="samsung",
    steps=(
        Step(
            title="Turn off viewing information and ad personalisation",
            path=("Settings", "Support", "Terms & Policy"),
            actions=(
                "Turn off 'Viewing Information Services' (on some sets called 'SyncPlus and "
                "Marketing').",
                "Turn off 'Interest-Based Advertisement'.",
                "Turn off 'Voice Recognition Services' if you don't use voice control.",
            ),
            why="Stops the TV recognising what is on screen and using it for targeted ads.",
            undo="Switch them back on in the same list.",
            varies=True,
            note="On 2015 (J) models the same list is under MENU > Smart Hub > Terms & Policy.",
            sources=(SRC_CONSUMER_REPORTS, SRC_RECLAIM),
        ),
        Step(
            title="Reset the advertising ID",
            path=("Settings", "Support", "Terms & Policy", "Reset PSID"),
            actions=("Select Reset PSID if your TV lists it; not every model has it.",),
            why="Gives the TV a new advertising ID, separate from what was collected before.",
            undo="Nothing to undo.",
            varies=True,
        ),
        Step(
            title="Stop Smart Hub opening by itself",
            path=("Settings", "General", "Smart Features"),
            actions=("Turn off 'Autorun Smart Hub' and 'Autorun Last App' if they are listed.",),
            why="The TV starts on your input instead of the home screen full of promotions.",
            undo="Switch them back on.",
            varies=True,
        ),
        Step(
            title="Keep software updates on",
            path=("Settings", "Support", "Software Update"),
            actions=("Turn on Auto Update, then run Update Now once.",),
            why="Security fixes for these models arrive only through software updates.",
            undo="Turn Auto Update off.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="samsung-tizen-2019",
    title="Samsung Tizen TV 2019-2021: privacy clean-up with the remote",
    applies_to="Samsung TVs from 2019 to 2021 (model letters R, T and AU)",
    intro="Open Settings with the remote's gear button or from Home. Each step can be undone.",
    dns_brand="samsung",
    steps=(
        Step(
            title="Turn off viewing information and ad personalisation",
            path=("Settings", "Support", "Terms & Privacy", "Privacy Choices"),
            actions=(
                "Turn off 'Viewing Information Services'.",
                "Turn off 'Interest-Based Advertisements' and any other optional notice you "
                "don't want.",
            ),
            why="Stops the TV recognising what is on screen and using it for targeted ads.",
            undo="Tick the same items again.",
            note="On some 2021 sets use Settings > All Settings > General & Privacy > Terms & "
                 "Privacy, or Home > Privacy Choices.",
            sources=(SRC_CONSUMER_REPORTS, SRC_IMC_2024),
        ),
        Step(
            title="Reset the advertising ID",
            path=("Settings", "Support", "Terms & Privacy", "Reset PSID"),
            actions=("Select Reset PSID if your TV lists it.",),
            why="Gives the TV a new advertising ID, separate from what was collected before.",
            undo="Nothing to undo.",
            varies=True,
        ),
        Step(
            title="Turn off the voice wake word",
            path=("Settings", "General", "Voice", "Bixby Voice Settings"),
            actions=("Turn Voice Wake-up off.",),
            why="The TV stops listening for its wake word.",
            undo="Turn Voice Wake-up on again.",
            varies=True,
            note="It is greyed out on TVs without a built-in microphone.",
        ),
        Step(
            title="Keep software updates on",
            path=("Settings", "Support", "Software Update"),
            actions=("Turn on Auto Update.",),
            why="Security fixes arrive through software updates.",
            undo="Turn Auto Update off.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="samsung-tizen-2022",
    title="Samsung Tizen TV 2022 and later: privacy clean-up with the remote",
    applies_to="Samsung TVs from 2022 on (model letters B, C, D and F, for example BU8000, "
               "CU7700, DU7000, U8000F)",
    intro="Open Settings > All Settings. Each step can be undone.",
    dns_brand="samsung",
    steps=(
        Step(
            title="Turn off viewing information and ad personalisation",
            path=("Settings", "All Settings", "General & Privacy", "Terms & Privacy",
                  "Privacy Choices"),
            actions=(
                "Turn off 'Viewing Information Services'.",
                "Turn off 'Interest-Based Advertisements', 'Customization Service' and other "
                "optional items you see.",
            ),
            why="Stops the TV recognising what is on screen and using it for targeted ads.",
            undo="Tick the same items again.",
            note="2025 models show these directly under Terms & Privacy.",
            sources=(SRC_CONSUMER_REPORTS, SRC_IMC_2024),
        ),
        Step(
            title="Reset the advertising ID",
            path=("Settings", "All Settings", "General & Privacy", "Terms & Privacy",
                  "Reset PSID"),
            actions=("Select Reset PSID if your TV lists it.",),
            why="Gives the TV a new advertising ID, separate from what was collected before.",
            undo="Nothing to undo.",
            varies=True,
        ),
        Step(
            title="Turn off the voice wake word",
            path=("Settings", "All Settings", "General & Privacy", "Voice", "Bixby Settings"),
            actions=("Turn Voice Wake-Up off.",),
            why="The TV stops listening for its wake word.",
            undo="Turn Voice Wake-Up on again.",
            varies=True,
            note="2025 and some 2023 models: Settings > All Settings > Advanced Features > Voice.",
        ),
        Step(
            title="Keep software updates on",
            path=("Settings", "All Settings", "Support", "Software Update"),
            actions=("Turn on Auto Update.",),
            why="Security fixes arrive through software updates.",
            undo="Turn Auto Update off.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="lg-webos",
    title="LG webOS TV: privacy clean-up with the remote",
    applies_to="LG smart TVs from 2014 on",
    intro="LG moves these settings between webOS versions, so look for the closest match. "
          "Each step can be undone.",
    dns_brand="lg",
    steps=(
        Step(
            title="Turn off Live Plus (content recognition)",
            path=("Settings", "All Settings", "General", "System", "Additional Settings"),
            actions=("Turn Live Plus off.",),
            why="Live Plus identifies what is on screen, including what comes in over HDMI.",
            undo="Turn Live Plus on again.",
            varies=True,
            note="Older webOS: Settings > All Settings > General > LivePlus.",
            sources=(SRC_CONSUMER_REPORTS, SRC_IMC_2024),
        ),
        Step(
            title="Limit ad tracking",
            path=("Settings", "All Settings", "General", "System", "Additional Settings",
                  "Advertisement"),
            actions=(
                "Turn on Limit Ad Tracking.",
                "Where your region shows 'Do Not Sell My Personal Information', turn it on.",
            ),
            why="Ads stay, but stop being targeted using your viewing.",
            undo="Switch the same options back.",
            varies=True,
        ),
        Step(
            title="Withdraw optional agreements",
            path=("Settings", "All Settings", "Support", "Privacy & Terms", "User Agreements"),
            actions=(
                "Untick optional agreements such as Viewing Information, Voice Information "
                "and Interest-Based Recommendations.",
                "Keep the required Terms of Use, or most smart features stop.",
            ),
            why="These consents allow LG to collect viewing and voice data.",
            undo="Accept them again in the same screen.",
            varies=True,
        ),
        Step(
            title="Turn off home-screen promotions",
            path=("Settings", "All Settings", "General", "System", "Additional Settings",
                  "Home Settings"),
            actions=("Turn off Home Promotion and Content Recommendation.",),
            why="Removes promoted tiles from the home screen.",
            undo="Switch them back on.",
            varies=True,
        ),
        Step(
            title="Keep software updates on",
            path=("Settings", "All Settings", "Support", "Software Update"),
            actions=("Turn on Allow Automatic Updates.",),
            why="Security fixes arrive through software updates.",
            undo="Turn automatic updates off.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="roku",
    title="Roku and Roku TV: privacy clean-up with the remote",
    applies_to="Roku players and TVs with Roku built in",
    intro="Roku renames these options between software versions; each one can be undone.",
    dns_brand="roku",
    steps=(
        Step(
            title="Limit ad personalisation",
            path=("Settings", "Privacy", "Advertising"),
            actions=(
                "Turn off 'Personalize ads' (older software: tick 'Limit ad tracking').",
                "Select 'Reset advertising identifier'.",
            ),
            why="Ads stay, but stop being targeted using your viewing.",
            undo="Switch ad personalisation back on.",
            varies=True,
        ),
        Step(
            title="Stop content recognition on TV inputs",
            path=("Settings", "Privacy", "Smart TV experience"),
            actions=("Turn off 'Use info from TV inputs'.",),
            why="Stops the TV recognising what plays from the antenna and HDMI inputs.",
            undo="Turn it on again.",
            varies=True,
            note="Only TVs with Roku built in have this, not streaming sticks.",
        ),
        Step(
            title="Limit microphone access",
            path=("Settings", "Privacy", "Microphone"),
            actions=("Set channel microphone access to 'Prompt' or 'Never'.",),
            why="Channels can't use the remote's microphone without asking.",
            undo="Set it back to 'Always'.",
            varies=True,
        ),
        Step(
            title="Limit control from other devices",
            path=("Settings", "System", "Advanced system settings", "Control by mobile apps"),
            actions=("Set Network access to 'Limited', or 'Disabled' if you don't use a phone "
                     "remote.",),
            why="By default any device on your network can control the Roku without a password.",
            undo="Set Network access back to 'Default'.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="vizio",
    title="Vizio SmartCast TV: privacy clean-up with the remote",
    applies_to="Vizio smart TVs",
    intro="Each step can be undone.",
    dns_brand="vizio",
    steps=(
        Step(
            title="Turn off Viewing Data",
            path=("Menu", "Admin & Privacy", "Viewing Data"),
            actions=("Turn Viewing Data off.",),
            why="Viewing Data is Vizio's content recognition; it reports what you watch.",
            undo="Turn it on again.",
            varies=True,
            note="Older SmartCast menus: Menu > System > Reset & Admin > Viewing Data.",
            sources=(SRC_FTC_VIZIO,),
        ),
        Step(
            title="Limit ad tracking",
            path=("Menu", "Admin & Privacy", "Advertising"),
            actions=("Turn on Limit Ad Tracking, and reset the advertising ID if offered.",),
            why="Ads stay, but stop being targeted using your viewing.",
            undo="Turn it off again.",
            varies=True,
        ),
    ),
))

_register(Guide(
    id="android-tv",
    title="Android TV: privacy clean-up with the remote",
    applies_to="TVs and boxes with Android TV (the home screen before Google TV), for example "
               "many Sony, Philips, TCL, Xiaomi and NVIDIA Shield models",
    intro="Settings names differ between makers. Each step can be undone.",
    dns_brand="acr",
    steps=(
        Step(
            title="Turn off usage and diagnostics",
            path=("Settings", "Device Preferences", "Usage & Diagnostics"),
            actions=("Turn it off.",),
            why="Stops usage and crash reports being sent to Google.",
            undo="Turn it on again.",
            varies=True,
        ),
        Step(
            title="Calm the home screen",
            path=("Settings", "Device Preferences", "Home screen"),
            actions=(
                "Turn off 'Enable video previews' and 'Enable audio previews'.",
                "Under the channel or row settings, switch off rows you don't want.",
            ),
            why="Removes autoplaying previews and promoted rows.",
            undo="Switch them back on.",
            varies=True,
        ),
        Step(
            title="Opt out of ad personalisation",
            path=("Settings", "Privacy", "Ads"),
            actions=("Choose 'Opt out of Ads Personalization' or 'Delete advertising ID'.",),
            why="Ads stop being targeted using your activity.",
            undo="Opt in again.",
            varies=True,
            note="On older versions look under Settings > Device Preferences > About, or "
                 "Settings > Google.",
        ),
        _VENDOR_ACR_STEP,
        _android_debloat_step(("Settings", "Device Preferences", "About", "Build")),
    ),
))

_register(Guide(
    id="google-tv",
    title="Google TV: privacy clean-up with the remote",
    applies_to="TVs and streamers with Google TV, for example Sony 2021 and later, TCL, "
               "Hisense and Chromecast with Google TV",
    intro="Each step can be undone except Basic TV, which needs a reset to leave.",
    dns_brand="acr",
    steps=(
        Step(
            title="Turn on Apps only mode",
            path=("Settings", "Accounts & Profiles", "your account", "Apps only mode"),
            actions=("Turn Apps only mode on.",),
            why="Removes Google's recommendation rows from the home screen; your apps keep "
                "working.",
            undo="Turn Apps only mode off.",
            varies=True,
            note="Google Assistant and personal recommendations are off while it is on.",
        ),
        Step(
            title="Turn off usage and diagnostics",
            path=("Settings", "Privacy", "Usage & Diagnostics"),
            actions=("Turn it off.",),
            why="Stops usage and crash reports being sent to Google.",
            undo="Turn it on again.",
            varies=True,
        ),
        Step(
            title="Delete the advertising ID",
            path=("Settings", "Privacy", "Ads"),
            actions=("Choose 'Delete advertising ID' (older versions: 'Opt out of Ads "
                     "Personalization').",),
            why="Ads stop being targeted using your activity.",
            undo="A new ID is created if you opt in again.",
            varies=True,
        ),
        Step(
            title="Turn off location if nothing needs it",
            path=("Settings", "Privacy", "Location"),
            actions=("Turn location off.",),
            why="Apps can't read the TV's approximate location.",
            undo="Turn location on again.",
            varies=True,
        ),
        _VENDOR_ACR_STEP,
        Step(
            title="Most private option: Basic TV",
            path=("Setup screen", "Set up basic TV"),
            actions=("Choose Basic TV during setup: no Google account or internet, while the "
                     "antenna and HDMI inputs keep working.",),
            why="An offline TV can't send viewing data.",
            undo="Leaving Basic TV needs a factory reset.",
            sources=(SRC_GOOGLE_BASIC_TV,),
        ),
        _android_debloat_step(("Settings", "System", "About", "Android TV OS build")),
    ),
))

_register(Guide(
    id="fire-tv",
    title="Amazon Fire TV: privacy clean-up with the remote",
    applies_to="Fire TV sticks, cubes and TVs with Fire TV built in",
    intro="Each step can be undone.",
    dns_brand="amazon",
    steps=(
        Step(
            title="Turn off data collection and interest-based ads",
            path=("Settings", "Preferences", "Privacy Settings"),
            actions=(
                "Turn off Device Usage Data.",
                "Turn off Collect App Usage Data.",
                "Turn off Interest-based Ads.",
            ),
            why="Stops usage reporting to Amazon and ad targeting based on it.",
            undo="Switch them back on.",
            varies=True,
        ),
        Step(
            title="Stop autoplay on the home screen",
            path=("Settings", "Preferences", "Featured Content"),
            actions=("Turn off Allow Video Autoplay and Allow Audio Autoplay.",),
            why="The home screen stops playing promoted trailers.",
            undo="Switch them back on.",
            varies=True,
        ),
        _android_debloat_step(
            ("Settings", "My Fire TV", "About"),
            extra_note="On Fire TV, press the device name seven times to unlock Developer "
                       "Options. Fire OS keeps Amazon's home screen; cleantv only disables apps.",
        ),
    ),
))

_register(Guide(
    id="generic",
    title="Any smart TV: privacy checklist",
    applies_to="TVs without a dedicated guide",
    intro="Menu names differ by maker. Look for the closest match; each step can be undone.",
    steps=(
        Step(
            title="Turn off content recognition and viewing data",
            path=("Settings", "Privacy, Terms or Support"),
            actions=(
                "Look for settings named Viewing Information, ACR, Live Plus, SyncPlus, Smart "
                "TV experience or Viewing Data, and switch them off.",
                "Untick optional consents such as interest-based ads, voice data and "
                "marketing. Keep the required terms if you use apps.",
            ),
            why="These are the switches that let a TV report what you watch.",
            undo="Switch them back on.",
            varies=True,
            sources=(SRC_IMC_2024,),
        ),
        Step(
            title="Limit ad tracking",
            path=("Settings", "Privacy or Advertising"),
            actions=("Turn on 'Limit ad tracking' or turn off 'Personalised ads', and reset the "
                     "advertising ID.",),
            why="Ads stay, but stop being targeted.",
            undo="Switch it back.",
            varies=True,
        ),
        Step(
            title="Turn off always-listening voice",
            path=("Settings", "Voice or Assistant"),
            actions=("Turn off the wake word or the far-field microphone if you don't use "
                     "voice control.",),
            why="The TV stops listening for a wake word.",
            undo="Switch it back on.",
            varies=True,
        ),
        Step(
            title="Keep software updates on",
            path=("Settings", "Support or System", "Software Update"),
            actions=("Turn on automatic updates.",),
            why="Security fixes arrive through software updates.",
            undo="Turn automatic updates off.",
            varies=True,
        ),
    ),
))


def all_steps(guide: Guide) -> List[Step]:
    """Platform steps followed by the network steps every TV gets."""
    steps = list(guide.steps)
    for step in NETWORK_STEPS:
        actions = tuple(a.replace("{brand}", guide.dns_brand) for a in step.actions)
        steps.append(Step(**{**asdict(step), "actions": actions}))
    return steps


def resolve(info: Optional[TVInfo], platform: Optional[str]) -> Optional[Guide]:
    if platform:
        return GUIDES[platform]
    if info and info.guide:
        return GUIDES.get(info.guide)
    return None


def render_text(guide: Guide, info: Optional[TVInfo] = None, width: int = 88) -> str:
    out: List[str] = [guide.title, "=" * min(len(guide.title), width)]
    if info and info.brand:
        out.extend(_wrap(info.summary(), width, 0, 0))
        for note in info.notes:
            out.extend(_wrap(f"Note: {note}", width, 0, 6))
    out.extend(_wrap(f"Applies to: {guide.applies_to}.", width, 0, 0))
    out.append("")
    out.extend(_wrap(guide.intro, width, 0, 0))
    for number, step in enumerate(all_steps(guide), 1):
        out.append("")
        flag = "  [menu names vary]" if step.varies else ""
        out.append(f"{number}. {step.title}{flag}")
        if step.path:
            out.extend(_wrap(f"Where: {' > '.join(step.path)}", width, 3, 10))
        for action in step.actions:
            out.extend(_wrap(f"- {action}", width, 5, 7))
        out.extend(_wrap(f"Why:   {step.why}", width, 3, 10))
        out.extend(_wrap(f"Undo:  {step.undo}", width, 3, 10))
        if step.note:
            out.extend(_wrap(f"Note:  {step.note}", width, 3, 10))
    sources = _sources(guide)
    if sources:
        out.append("")
        out.append("Sources:")
        out.extend(f"  {url}" for url in sources)
    out.append("")
    out.extend(_wrap(
        "[menu names vary] means the setting exists on these TVs but its name or place "
        "changes between models and software versions: look for the closest match.",
        width, 0, 0))
    return "\n".join(out) + "\n"


def render_markdown(guide: Guide, info: Optional[TVInfo] = None) -> str:
    out: List[str] = [f"# {guide.title}", ""]
    if info and info.brand:
        out.append(f"**Your TV:** {info.summary()}")
        out.append("")
        for note in info.notes:
            out.append(f"> {note}")
            out.append("")
    out.append(f"**Applies to:** {guide.applies_to}.")
    out.append("")
    out.append(guide.intro)
    for number, step in enumerate(all_steps(guide), 1):
        out.append("")
        flag = " *(menu names vary)*" if step.varies else ""
        out.append(f"## {number}. {step.title}{flag}")
        out.append("")
        if step.path:
            out.append(f"**Where:** {' > '.join(step.path)}")
            out.append("")
        for action in step.actions:
            out.append(f"- {action}")
        out.append("")
        out.append(f"**Why:** {step.why}")
        out.append("")
        out.append(f"**Undo:** {step.undo}")
        if step.note:
            out.append("")
            out.append(f"**Note:** {step.note}")
    sources = _sources(guide)
    if sources:
        out.append("")
        out.append("## Sources")
        out.append("")
        out.extend(f"- <{url}>" for url in sources)
    out.append("")
    out.append("*(menu names vary)* means the setting exists on these TVs but its name or place "
               "changes between models and software versions: look for the closest match.")
    out.append("")
    out.append("Generated by [Clean-your-tv](https://github.com/Rithik369/Clean-your-tv).")
    return "\n".join(out) + "\n"


def render_json(guide: Guide, info: Optional[TVInfo] = None) -> str:
    data = asdict(guide)
    data["steps"] = [asdict(step) for step in all_steps(guide)]
    if info:
        data["tv"] = info.to_dict()
    return json.dumps(data, indent=2, ensure_ascii=True) + "\n"


def _wrap(text: str, width: int, indent: int, hanging: int) -> List[str]:
    # Never split commands, file names or URLs at hyphens.
    return textwrap.wrap(text, width, initial_indent=" " * indent,
                         subsequent_indent=" " * hanging, break_on_hyphens=False,
                         break_long_words=False) or [" " * indent]


def _sources(guide: Guide) -> List[str]:
    seen: List[str] = []
    for step in all_steps(guide):
        for url in step.sources:
            if url not in seen:
                seen.append(url)
    return seen
