# Samsung Smart TV 2011-2014 (before Tizen): privacy clean-up with the remote

**Your TV:** Samsung UA32H4500FUXXL: 2014 model, 32 in (81 cm), LED-backlit LCD, Series 4 (H4500), sold in India. Platform: Samsung Smart TV, pre-Tizen platform (Orsay).

> TVs from this generation no longer receive software updates. Treat the TV as unpatched: keep it on a guest network, or offline if you use an external streaming box.

**Applies to:** Samsung Smart TVs from 2011 to 2014 (model letters D, E, F and H), for example UA32H4500.

These TVs run Samsung's platform from before Tizen. There is no developer bridge, so nothing can be removed from a computer: every step is done with the remote, and each one can be undone. Menu names are from 2014 (H) models; on other years the same items may sit under 'Smart Hub' instead of 'Smart Features'. The TV's own manual (MENU > Support > e-Manual) shows the exact path for your set.

## 1. Check for a final software update *(menu names vary)*

**Where:** MENU > Support > Software Update > Update now

- Select Update now and let the TV install anything it finds.
- If it reports that the software is up to date, move on.

**Why:** Installs the last firmware Samsung released for your TV, with its last security fixes.

**Undo:** Not needed.

## 2. Withdraw consent for viewing data and marketing

**Where:** MENU > Smart Features > Terms & Policy

- Open each optional notice, for example 'SyncPlus and Marketing', 'Interest-Based Advertising' or a Yahoo privacy notice. The list differs by region.
- In each optional notice, untick 'I agree' (or 'I consent') and confirm.
- Keep the main Smart Hub Terms & Conditions and Privacy Policy if you still use apps: declining those switches most smart features off.

**Why:** 'SyncPlus and Marketing' is the older name of Samsung's viewing-information service, which can recognise what is on screen and use it for advertising.

**Undo:** Open the same notice and tick 'I agree' again.

## 3. Switch off pop-up apps and notifications *(menu names vary)*

**Where:** MENU > Smart Features > Apps Settings

- Set Auto Ticker to Off.
- Turn push notifications off.
- Turn SyncPlus off if it is listed here.

**Why:** Stops apps drawing tickers, offers and interactive ads over live TV.

**Undo:** Switch the same options back on.

## 4. Delete apps you never use *(menu names vary)*

**Where:** SMART HUB button > Apps

- Highlight an app you don't use, open its options (hold the Enter button or press TOOLS) and choose Delete.
- Apps that came with the TV often can't be deleted on this generation; that is expected.

**Why:** Fewer apps means fewer services contacting the internet in the background.

**Undo:** Reinstall the app from Samsung Apps.

## 5. Sign out of the Samsung account if you don't need it *(menu names vary)*

**Where:** MENU > Smart Features > Samsung Account

- Choose Log Out, or remove the account from the TV.

**Why:** Without an account, less of your viewing is tied to your identity.

**Undo:** Sign in again from the same menu.

## 6. Remove devices you don't recognise *(menu names vary)*

**Where:** MENU > Network

- Open the list of devices allowed to control or share with the TV (often 'Multimedia Device Settings' or 'AllShare Settings').
- Deny or delete phones and computers you don't recognise, and turn off sharing you never use.

**Why:** Allowed devices can send remote-control commands and media to the TV over your network.

**Undo:** Allow the device again the next time it asks.

## 7. Optional deep clean: reset Smart Hub

**Where:** MENU > Smart Features > Smart Hub Reset

- Enter the PIN (0000 unless you changed it) and confirm.
- When Smart Hub asks again, accept only the terms you want.

**Why:** Removes downloaded apps, Samsung accounts and Smart Hub settings in one go.

**Undo:** Not reversible: reinstall apps and sign in again.

**Note:** A full factory reset (MENU > Support > Self Diagnosis > Reset) also erases channels and picture settings; keep it for selling the TV.

## 8. Most private option: keep the TV offline *(menu names vary)*

**Where:** MENU > Network > Network Settings

- If you watch through a set-top box, a streaming stick or an antenna, disconnect the TV from Wi-Fi (or unplug its network cable).
- Use a streaming stick that still gets updates for apps. 'cleantv android' can debloat Android TV, Google TV and Fire TV sticks.

**Why:** An offline TV can't send viewing data, and a TV from 2011-2014 no longer gets security fixes.

**Undo:** Reconnect in Network Settings.

## 9. Put the TV on a guest or IoT network

**Where:** Your router's app or admin page

- Turn on the guest (or IoT) Wi-Fi network.
- On the TV, forget your main Wi-Fi and join the guest network instead.
- Casting from a phone may then need the phone on the guest network as well.

**Why:** A TV that misbehaves, or no longer gets security fixes, can't reach your laptop and phone from there.

**Undo:** Join the TV to your main Wi-Fi again.

## 10. Block TV trackers with DNS

**Where:** Your computer

- Run 'cleantv dns --brand samsung --out tv-blocklist.txt'.
- Load the file into Pi-hole, AdGuard Home or your router's blocklist.
- Update and clock servers are never included, so the TV keeps working and keeps getting fixes.

**Why:** Stops tracking that the TV's own settings don't cover.

**Undo:** Remove the list from your blocker.

## 11. Check what the TV exposes on your network

**Where:** Your computer

- Find the TV's IP address in its network status screen, or run 'cleantv discover'.
- Run 'cleantv exposure <tv-ip>' and follow the advice for any open port.

**Why:** Shows remote-control and debugging services that other devices on your network can reach.

**Undo:** Nothing to undo: the check changes nothing on the TV.

## Sources

- <https://cord-cutters.gadgethacks.com/how-to/disable-interactive-pop-up-ads-your-samsung-smart-tv-0160534/>
- <https://reclaimthenet.org/turn-off-samsung-smart-tv-tracking>
- <https://www.samsung.com/ae/support/tv-audio-video/reset-the-smart-hub-on-a-samsung-tv/>
- <https://media.defense.gov/2023/Feb/22/2003165170/-1/-1/0/CSI_BEST_PRACTICS_FOR_SECURING_YOUR_HOME_NETWORK.PDF>

*(menu names vary)* means the setting exists on these TVs but its name or place changes between models and software versions: look for the closest match.

Generated by [Clean-your-tv](https://github.com/Rithik369/Clean-your-tv).
