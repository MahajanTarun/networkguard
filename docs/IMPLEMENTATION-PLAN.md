# Implementation plan

Eight milestones. Each ends with something usable and a gate that must pass before the next begins.

```text
M0 Prove risks ─> M1 Home DNS ─> M2 Controller ─> M3 Dashboard ─┬─> M4 ESP32 ───┐
                                                                ├─> M5 Android ─┼─> M7 Release 1.0
                                                                └─> M6 Office ──┘
```

M4, M5 and M6 are independent and can run in parallel.

**Size** compares milestones with each other: S, M, L. The original conversation estimated 12 to 13 weeks for two developers. That figure did not include central management, the custom Android app or the Android server mode, so do not plan against it. Set dates after M0 and M1 show the real pace.

## M0. Prove the risky assumptions (S)

Small throwaway experiments. Record each result in `docs/decisions/`.

| # | Question | If the answer is no | Status |
|---|---|---|---|
| S1 | Does AdGuard Home handle about 1.3 million rules, including `$ctag` lists, with acceptable memory and latency on the target server? | Smaller lists, or one instance per profile | Passed on a Mac, repeat on the server |
| S2 | Can a client carry several tags, and which client wins when CIDRs overlap? | One instance per profile | **Passed** |
| S3 | Will AdGuard Home load lists from `http://127.0.0.1:8080`? | Serve them as local files | **Passed** |
| S4 | Does stock ESP32 firmware accept our CA with an IP-address certificate? | Public DNS name and certificate | Needs the board |
| S5 | Does the 239,555-domain compact list load fully on the actual board? | Lower the budget, use smaller lists | Needs the board |
| S6 | Does the home router allow custom DHCP DNS and turning off IPv6 DNS? | AdGuard Home DHCP, or a different router | Needs the router |

S1 to S3 results: [decision 0001](decisions/0001-adguard-client-tags.md). Repeat them on the server with `tests/m0/run.sh`.

**Gate:** S1 to S5 answered with recorded measurements. Architecture updated if anything failed.

**Needs:** the Ubuntu server, one ESP32-S3 N16R8, access to the router.

## M1. Home DNS filtering (S)

Useful on its own. Built as `controller/networkguard/home`, started with `./networkguard.sh start`, instead of a separate `deploy/home`.

- [x] Licence: Apache-2.0
- [x] Repository, contribution guide, CI skeleton
- [x] AdGuard Home only, version pinned by digest
- [ ] Installer with checks for port 53, static address and an existing DNS server
- [x] Compiled lists with a profile per home and per device, wider TV, adult and scam coverage
- [x] Undo and recovery guide ([user guide](USER-GUIDE.md#3-undo)), not yet tried on a real router
- [x] DNS probe after every start, and a `check` command

**Gate:** 7 days as the home's DNS server with no unplanned outage. The undo steps have been tried for real.

## M2. Policy engine and controller (L)

- [ ] Database migration 0001 from [doc 5](05-database-schema.md)
- [ ] Policy JSON Schema and shared fixture file
- [x] Compiler: fetch, parse, merge, validate, emit ([doc 3](03-policy-and-blocklists.md))
- [x] Block whole endings such as `.xxx` on AdGuard Home
- [ ] Profiles, assignments, rules, precedence
- [ ] AdGuard Home adapter with contract tests
- [ ] Reconciler, probe, rollback
- [ ] Sign-in, roles, API tokens, audit log
- [ ] Device pause, `/check`, hourly statistics
- [ ] Adopt an existing AdGuard Home and import its manual rules
- [ ] Backup and restore commands

Build order: compiler, then adapter, then reconciler, then API. The first three can be tested without a user interface.

**Gate:** tests P1 to P10 and R1 to R4, R8 to R10 pass. Two devices in one home receive different profiles through the API.

## M3. Dashboard (M)

- [ ] First-run setup and sign-in
- [ ] Overview: health, totals, blocked percentage
- [ ] Devices and groups, including newly seen devices
- [ ] Profiles and rules
- [ ] Check tool: "why is this blocked?" with one-click allow
- [ ] Lists: sources, sizes, held updates, rollback
- [ ] Query log, nodes, settings, audit log
- [ ] Usable on a phone, keyboard accessible, light and dark

**Gate:** someone who did not build it can install it, assign a profile, and fix a wrongly blocked site using only the documentation.

**Release 0.1 (home, Linux).**

## M4. ESP32 appliance (M)

- [ ] Reproducible build of stock v5.1 with the 16 MB partition table
- [ ] ESP32 adapter: provision, reload, pause, status, probe
- [ ] Compact lists with the 250,000 limit
- [ ] `/l/{secret}` endpoint and CA upload
- [ ] Guides: with controller, and standalone
- [ ] Decide on a fork, based on evidence

**Gate:** E1 to E7 pass on the real board.

## M5. Android (L)

- [ ] **5a** Tested RethinkDNS guide for phones, tablets and TV
- [ ] **5b** App: filter engine passing the shared fixtures
- [ ] **5b** `VpnService`, DNS-over-HTTPS upstream, offline lists
- [ ] **5b** QR enrolment, signed policy, statistics, pause
- [ ] **5b** Signing key, developer verification, F-Droid and APK release
- [ ] **5c** Experimental server mode, limited to the 72-hour trial

5a can ship as soon as M1 is complete.

**Gate:** A1 to A7 pass on the minimum device set. A8 is reported but does not block release.

## M6. Office and central management (L)

- [ ] Networks and VLANs, one profile each
- [ ] Two-node deployment and secured link to the second node
- [ ] Firewall and internal-DNS guides
- [ ] Reports and the staff notice template
- [ ] Central mode: enrolment, signed bundles, health reports
- [ ] Central dashboard: sites, shared profiles, version status

Build two-node office support first. Central management comes after it and can move to a later release without affecting the rest.

**Gate:** R5 and R11 pass. Four VLANs show four different policies. Two sites keep filtering for 24 hours with the central server off.

## M7. Release 1.0 (M)

- [ ] Security checklist in [doc 8](08-security-privacy.md)
- [ ] Load and 7-day soak tests
- [ ] Restore and upgrade tests from the previous release
- [ ] One-week false-positive review
- [ ] Pilot in one real home and one real office
- [ ] Final documentation, signed images and release notes

**Gate:** both pilots run for 14 days with no unresolved critical issue.

## Fixed waiting time

These periods cannot be shortened by adding people: M1 7 days, E6 7 days, M7 soak 7 days, false-positive review 7 days, pilots 14 days. Some can overlap.

## Roles

| Role | Main work |
|---|---|
| Backend | M2, M6 central |
| Frontend | M3 |
| Embedded | M0 S4 and S5, M4 |
| Android | M5 |
| DevOps and QA | M0, M1, M6 network, M7 |

One person can cover several roles by doing M4, M5 and M6 in sequence.

## Main risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Tag approach is too slow or uses too much memory on the server | Low | High | Repeat S1 there, fallback ready |
| Compact list outgrows the ESP32 | High over time | Medium | Hard limit, alert, smaller lists |
| A blocklist breaks an important site | High | Medium | Check tool, quick allow, rollback |
| DNS outage blamed on us | Medium | High | Two nodes in offices, printed undo steps |
| AdGuard Home API changes | Medium | Medium | Pinned version, weekly contract test |
| Android vendors stop the app | High | Medium | Device tests, guidance, router filtering at home |
| Android installation rules tighten | High | Medium | Verify early, F-Droid |
| Too much scope for the team | High | High | Release 0.1 after M3. Drop 5c first, then central mode. |

## Start here

1. Check that the name is free to use (D2 in [doc 1](01-requirements.md)).
2. Repeat S1 on the Ubuntu server with `tests/m0/run.sh`, and order the ESP32-S3 N16R8.
3. Begin M1 on the home network.
