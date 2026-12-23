# 1. Requirements and decisions

## 1.1 Goal

Block ads, trackers, malicious domains and adult content for every device on a home or office network, from one shared policy, on three platforms:

| Platform | Role |
|---|---|
| Linux/Ubuntu server | Reference platform. Full features, home and office. |
| ESP32-S3 | Low-cost standalone DNS appliance for one home or small network. |
| Android (old and new) | Protects a single phone, tablet or TV, including away from home. Experimental: an old device acting as a DNS server. |

## 1.2 Decisions already made

From the ChatGPT conversation of 14 December 2026, unless dated otherwise:

| Decision | Choice | Consequence |
|---|---|---|
| Linux deployment | Home **and** office | One codebase, two deployment profiles. Networks/VLANs are in the data model from day one. |
| Android | Client **and** server mode | Client is a supported product. Server mode is experimental and never blocks a release. |
| Management | Hybrid | Each site is managed locally and works alone. A central server is optional. |
| Scope | Open source | Public licence, public docs, no dependency on a paid service. |
| Licence (decided 23 December 2026) | Apache-2.0 for our own code | Any ESP32 firmware fork stays AGPL-3.0 and is kept separate. |

Country/ISP-scale filtering was discussed and is **out of scope**.

## 1.3 Corrections to the original conversation

The conversation's last answer (the final specification) did not load, so these documents replace it. Checking the earlier answers against current sources on 22 December 2026 changed several points:

| The conversation said | What is true | Effect on the design |
|---|---|---|
| One ESP32 can hold HaGeZi Normal + HaGeZi NSFW | Merged, they are **510,864** domains. The firmware holds about 288,000 at most. | ESP32 gets its own smaller, size-checked list ([doc 3](03-policy-and-blocklists.md)). |
| Central ESP32 management needs a custom firmware receiver | Stock firmware v5.1 can already download a list from any HTTPS URL and trust an uploaded CA. | Manage stock firmware first. A fork is optional, later work. |
| AdGuard Home can use separate lists per client | Blocklists are global. The client API has no list field. | Optional categories are applied with client-tag rules ([doc 3](03-policy-and-blocklists.md)). |
| Devices can be identified by MAC address | AdGuard Home matches by MAC only when it is also the DHCP server. | Default to reserved IPs and per-network policy. |
| "Family" and "Strict" profiles | The two were defined identically. | Strict now adds gambling, bypass blocking and tighter services. |
| Build an Android ad-blocking app | Google Play lists blocking ads in other apps as a violation. | Ship through F-Droid and signed APKs, not Play. |

## 1.4 Functional requirements

P0 = first release, P1 = office release, P2 = later.

| ID | Requirement | Priority | Linux | ESP32 | Android |
|---|---|---|---|---|---|
| F1 | Block ads and trackers | P0 | Yes | Yes | Yes |
| F2 | Block adult domains | P0 | Yes | Reduced list | Yes |
| F3 | Block malware/phishing domains | P0 | Yes | Reduced list | Yes |
| F4 | Custom allow and block rules | P0 | Yes | Yes | Yes |
| F5 | Profiles: Basic, Family, Strict, Custom | P0 | Yes | One per appliance | One per device |
| F6 | Different profile per network/VLAN | P1 | Yes | No | n/a |
| F7 | Different profile per device or group | P0 | Yes | No | n/a |
| F8 | Pause filtering for a set time | P0 | Per device | Whole appliance | Yes |
| F9 | Safe Search | P1 | Yes | No | P2 |
| F10 | Statistics | P0 | Per device | Totals only | On device |
| F11 | Query log with limited retention | P0 | Yes | No | On device, off by default |
| F12 | List update, validation and rollback | P0 | Yes | Yes | Yes |
| F13 | Keep filtering when the controller is down | P0 | Yes | Yes | Yes |
| F14 | Redundant DNS | P1 | Two nodes | Two units | n/a |
| F15 | Roles and audit log | P1 | Yes | n/a | n/a |
| F16 | Optional central management of several sites | P1 | Yes | Through its site | P2 |
| F17 | Backup and restore | P0 | Yes | Re-provision | Re-enrol |

## 1.5 Non-functional targets

These are targets to test against, not measured results.

| Area | Target |
|---|---|
| Added latency, blocked or cached answer | p95 under 10 ms on wired LAN |
| Policy change reaches a Linux node | Under 30 seconds |
| Policy change reaches an ESP32 | Under 2 minutes, including download |
| DNS during a list update | No failed queries |
| Controller outage | No effect on DNS |
| Office with two nodes, one lost | Clients keep resolving, filtered |
| Query log retention | 24 hours home, 7 days office, configurable, can be off |

## 1.6 What DNS filtering cannot do

State this in the product and the README:

- YouTube video ads and Facebook/Instagram sponsored posts are generally not blocked, because they share domains with the content.
- It blocks whole domains, not single pages, images or posts.
- Android TV home-screen and streaming-app ads are only partly blocked.
- VPNs, DNS-over-HTTPS and hard-coded DNS can bypass it. Bypass can be made harder, not impossible ([doc 8](08-security-privacy.md)).
- An adult-content list is never complete. This is not a guarantee of child safety.

## 1.7 Open decisions

None of these block the first milestone.

| # | Question | Recommendation | Needed by |
|---|---|---|---|
| D2 | Public name | Search for conflicts with "NetworkGuard" before publishing | First public commit |
| D3 | Domain for certificates | Optional at home, needed for Android Private DNS | M5 |
| D4 | Who hosts a central server | Self-hosted only. No project-run service. | M6 |
