# 9. Testing plan

## 9.1 Layers

| Layer | Covers | Tools | Runs |
|---|---|---|---|
| Unit | Parsing, precedence, assignment, signatures | pytest, Vitest, JUnit | Every commit |
| Contract | Our adapter against the pinned AdGuard Home; a fake ESP32 HTTP server | pytest, Docker | Every commit |
| Integration | API, database, migrations up and down | pytest, PostgreSQL | Every commit |
| End to end | Policy change to real DNS answer | Compose, dnspython, Playwright | Every merge |
| Upstream watch | The contract tests against the newest AdGuard Home and ESP32 releases | Scheduled CI | Weekly |
| Hardware | ESP32 board, Android devices, TV | Manual checklist, scripts | Each milestone and release |
| Load and soak | Capacity, leaks | dnsperf | Release |

End-to-end tests use a local fake upstream DNS and small fixture lists, so results do not depend on the internet.

## 9.2 Policy tests

| ID | Test | Expected |
|---|---|---|
| P1 | Listed domain and a subdomain | Both blocked |
| P2 | `notexample.com` when `example.com` is listed | Resolves |
| P3 | Allow a subdomain of a blocked domain | Subdomain resolves, parent stays blocked |
| P4 | Device allow against network block | Allowed for that device only |
| P5 | Same adult domain from Basic, Family and Strict clients | Resolves, blocked, blocked |
| P6 | Unregistered device on the guest network | Gets the guest profile |
| P7 | Device moves from one VLAN to another | Gets the new network's profile |
| P8 | Pause 5 minutes, restart the controller at minute 2 | Filtering returns on time |
| P9 | A, AAAA, CNAME, HTTPS and PTR queries | Correct answers, no AAAA leak for blocked names |
| P10 | International domain names, mixed case, trailing dot | Same result as the plain form |

The same fixture file of domains and expected results runs against the Linux, ESP32 and Android engines, which keeps the platforms consistent.

## 9.3 Failure tests

| ID | Action | Expected |
|---|---|---|
| R1 | Stop the controller and database for an hour | DNS and filtering unaffected |
| R2 | List source returns an error page, an empty file, half a file | Old list stays, alert raised |
| R3 | List grows by 50% | Version held for approval |
| R4 | List contains the controller's own domain | Rejected |
| R5 | Stop one office node under load | Clients keep resolving, filtered |
| R6 | Cut power to the server, then the ESP32 | Both return without manual work, policy intact |
| R7 | Restart the router, disconnect the internet | Recovers by itself |
| R8 | Change AdGuard settings by hand | Reconciler corrects managed objects, leaves the rest |
| R9 | Kill the worker in the middle of applying | Next run completes, no mixed state |
| R10 | Restore a backup on a clean machine | Site works with its nodes |
| R11 | Replay an old central bundle; change one byte | Both rejected |

## 9.4 ESP32

| ID | Test | Pass |
|---|---|---|
| E1 | Load the real compact list | Loaded count equals artifact count, nothing cut off |
| E2 | Load exactly 250,000 domains | Loads, web page still responds |
| E3 | 200 queries per second for 10 minutes on Wi-Fi | Under 0.1% lost |
| E4 | Query during a reload | No failures |
| E5 | 20 power cuts at random moments | Recovers each time |
| E6 | 7 days on a real home network | No unplanned restart, memory stable |
| E7 | Wrong certificate on the list server | Refused. If the firmware accepts it, the option to skip checks must be off. |

## 9.5 Android

Minimum device set: Android 6 or 7, 9, 11, the latest version, one Android TV, and at least one phone from a maker with aggressive battery management.

| ID | Test | Pass |
|---|---|---|
| A1 | Shared policy fixtures | All match |
| A2 | Change between Wi-Fi, mobile data and airplane mode | DNS works within 5 seconds |
| A3 | 24 hours with the screen mostly off | Filter still active |
| A4 | Reboot | Filter restarts |
| A5 | Battery over 24 hours | Under 3% of capacity |
| A6 | Wi-Fi sign-in page (hotel, café) | Can be completed |
| A7 | Another VPN app starts | Clear message, no broken network |
| A8 | Server mode, 72 hours | See [doc 7](07-esp32-and-android.md) |

## 9.6 Load targets

| Deployment | Load | Pass |
|---|---|---|
| Home | 100 queries/s for 30 minutes | p95 under 10 ms for cached and blocked, no loss |
| Office, per node | 1,000 queries/s for 30 minutes | Same |
| Office, one node down | Full load on the other | Same |
| Soak | Normal load, 7 days | Memory growth under 5% after the first day |

Run from a wired client. Record hardware, list sizes and versions with each result.

## 9.7 False positives

Before each release, use the Family profile for a week on real networks and work through a fixed list: banking and UPI payments, government sites, shopping, video calls, streaming on Android TV, school and office tools, app stores and operating system updates. Every breakage becomes a documented allow rule or an upstream report.
