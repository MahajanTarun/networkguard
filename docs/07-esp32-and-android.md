# 7. ESP32 and Android

# Part A: ESP32-S3 appliance

## 7.1 Hardware

| Option | Use |
|---|---|
| ESP32-S3-WROOM-1 **N16R8** (16 MB flash, 8 MB PSRAM), Wi-Fi | Prototype. Confirm the marking on the module itself. |
| Waveshare ESP32-S3-ETH with 8 MB PSRAM, wired W5500 | Permanent installation |
| Waveshare ESP32-S3-POE-ETH | One cable, needs an 802.3af PoE switch or injector |

N8R8 boards also work, with less space for the stored list. Boards with 4 MB PSRAM or less are not supported. Use a dedicated 5 V adapter, not a desktop's USB port, because DNS stops when the PC sleeps.

## 7.2 What stock firmware v5.1 provides

Checked in its documentation and source code:

| Need | Available | How |
|---|---|---|
| Load a list from our controller | Yes | Any `https://` URL, port 443 only, under 128 characters |
| Trust our private certificate authority | Yes | Upload `CA.pem`, up to 64 KB |
| Allow rules inside a list | Yes | `@@\|\|domain^` |
| Block subdomains | Yes | Automatic |
| Remote reload and pause | Yes | `GET /control?...` with header `X-AdBlocker: 1` |
| Status and counters | Yes | `GET /status` as JSON. Counters reset on restart. |
| Keep the list after power loss | Yes | Flash snapshot |
| Different policy per device | **No** | One profile per appliance |
| IPv6 address | **No** | Turn off IPv6 DNS on the router |
| HTTPS for its own web page | Not in the default setup | Password travels in plain HTTP on the LAN |

Therefore the first version needs **no firmware changes**.

## 7.3 Provisioning

1. Flash v5.1 over USB. For 16 MB boards, copy `extras/partitions_16MB.csv` to `partitions.csv` first.
2. Join the device's setup hotspot, choose the Wi-Fi network, set a static IP and a web password.
3. Set **Max domains** to 300 and restart.
4. In the dashboard: Nodes, Add ESP32, then enter its address and password and choose a profile.
5. The controller uploads its CA certificate, sets the list URL `https://<controller-ip>/l/<secret>` and starts the download.
6. The controller confirms the loaded domain count matches the artifact and that no "Limit reached" message appears, then runs the DNS probe.
7. Set the router's DNS to the ESP32.

**To prove in M0:** that the firmware accepts a certificate issued for an IP address. The ESP32 uses external DNS for its own lookups, so it cannot resolve a LAN-only name. Fallback: a public DNS name with a public certificate that points to the controller's private address.

## 7.4 Synchronisation

| Event | Action |
|---|---|
| Policy or list changed | Controller requests a reload. DNS keeps answering during the download. |
| Controller offline | The device keeps its stored list and retries at its daily update |
| Device was offline | The reconciler sees the wrong domain count or missing URL and fixes it |
| Standalone, no controller | Point the device directly at public lists |

## 7.5 Limits to document

- For a home or small network. Never the only DNS server in an office.
- The maintainers measured at least 800 queries per second on this hardware. We must repeat this with our own list and board.
- Pairing an ESP32 with a Linux node as "backup" gives different filtering depending on which one a device happens to ask. Acceptable only if both use the same profile, and per-device rules will not apply on the ESP32.

## 7.6 Optional fork

Only if M4 shows a need: signed pull-based configuration, HTTPS administration, per-device policy. The firmware is AGPL-3.0, so a fork stays AGPL-3.0 and in its own directory or repository. Offer changes upstream first.

# Part B: Android

## 7.7 Options by situation

| Situation | Recommended method |
|---|---|
| Any device at home or the office | Nothing to install. Router DHCP provides filtered DNS. |
| Android 6 to 8, away from home | Phase 1: RethinkDNS. Phase 2: NetworkGuard app. |
| Android 9 and later, away from home | Same, or a WireGuard tunnel to the home server |
| Android TV | Network DNS. The app only where the TV supports VPN apps. |

**About Private DNS (Android 9+):** it needs a hostname with a publicly trusted certificate, not an IP address. If it is set to a server only reachable at home, the phone has **no working DNS** everywhere else. Use it only with a server reachable from where the phone is.

Only one VPN app can be active at a time, so the filtering app cannot run alongside a work VPN.

## 7.8 Phase 1: RethinkDNS guide

RethinkDNS is a maintained Apache-2.0 app that already filters on the device. We publish a tested setup guide, with screenshots, for the same categories. We found no documented way to configure it remotely, so there is **no central management** in this phase. F-Droid listed Android 6.0 as its minimum for v0.5.5z; recheck the current release.

## 7.9 Phase 2: NetworkGuard app

| Topic | Design |
|---|---|
| Language | Kotlin, Jetpack Compose |
| Android versions | Minimum API 23 (Android 6), subject to the device test in M5 |
| Interception | `VpnService` that routes **only** a virtual DNS address. Other traffic never enters the app. |
| Upstream | DNS-over-HTTPS over a protected socket |
| Matching | Memory-mapped sorted array of 64-bit domain hashes, checking the name and each parent. 300,000 entries take about 2.4 MB. |
| Policy | Enrol by QR code, then fetch signed policy and lists. Also works alone with public lists. |
| Offline | Last valid list stays active |
| Survival | Foreground service, restart on boot, guidance for always-on VPN and battery exemptions |
| Privacy | Query log off by default and never uploaded |

Hash collisions could block an innocent domain. At 64 bits and this list size the chance is negligible, and an allow rule fixes it.

Apps with their own encrypted DNS can still avoid the filter. The `bypass` list reduces this but does not remove it.

### Distribution

- **Not Google Play.** Its Device and Network Abuse policy lists "Apps that block or interfere with another app displaying ads" as a violation.
- Publish on F-Droid and as signed APKs with checksums on the releases page.
- Google is introducing developer verification for apps installed outside Play. It began on 30 September 2026 in Brazil, Indonesia, Singapore and Thailand for participating stores, and Google says it will become global in 2027. We found no specific date for India. Register the package name and signing key before the public release. Otherwise users face a multi-step "advanced flow".
- Back up the signing key offline. Losing it means users cannot update.

## 7.10 Phase 3: Android as a DNS server (experimental)

Idea: reuse an old phone or tablet as the network's DNS filter.

| Obstacle | Consequence |
|---|---|
| Apps without root cannot normally use port 53 | The server runs on another port, such as 5335 |
| Routers cannot hand out a DNS port through DHCP | Needs a router that can redirect DNS, or a rooted device |
| Android stops background apps | Foreground service, Wi-Fi lock, battery exemption |
| Old phones on permanent charge | Battery swelling is a real safety risk: limit charge or do not leave unattended |

The module reuses the app's filter engine with a UDP/TCP listener. It accepts only private source addresses and is labelled "Experimental" with these limits shown. **It is accepted** if one non-rooted device serves a test network for 72 hours through a redirecting router. If it fails, we publish the findings and stop. An ESP32-S3 does this job better.
