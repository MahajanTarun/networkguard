# 2. Technical architecture

## 2.1 Principles

1. **DNS never depends on management.** If the controller, database or central server stops, every node keeps answering with its last good policy.
2. **Use existing DNS engines.** AdGuard Home on Linux, ESP32_AdBlocker on ESP32. We build policy, list compilation and management.
3. **One policy, compiled per platform.** Nodes receive finished artifacts, not instructions to interpret.
4. **Validate, then activate.** A bad or oversized list never replaces a good one.
5. **Sites connect outwards.** The central server never needs a way into a home or office network.

## 2.2 System view

```text
                 OPTIONAL CENTRAL SERVER
              shared policies, site health, reports
                          ^
                          | HTTPS, started by the site
                          | signed policy down, totals up
==========================|================= site boundary ==========
                          |
   Admin browser --> [ Caddy :443 ] --> [ Controller ] --> [ PostgreSQL ]
                          |              API, dashboard,
                          |              list compiler,
                          |              reconciler
                          |                  |
             compiled list|                  | HTTP API
                          v                  v
                    [ ESP32-S3 ]      [ AdGuard Home ] x1 home, x2 office
                          ^                  ^
                          |     DNS :53      |
             home devices +--- (DHCP hands out the DNS address) ---+ LAN/VLAN devices

   [ Android app ]  gets its policy from the controller, filters on the device
```

## 2.3 Components

| Component | Technology | Responsibility |
|---|---|---|
| Controller API | Python 3.12 or later, FastAPI, SQLAlchemy, Alembic | Policy, devices, nodes, auth, audit |
| Worker | Same image, separate process | List downloads, compilation, reconciliation, statistics |
| Database | PostgreSQL 17 | Management data and hourly totals. **Not** raw DNS queries. |
| Dashboard | React, TypeScript, Vite | Static app served by Caddy |
| TLS front end | Caddy | HTTPS for dashboard, API, lists and DoH |
| Linux DNS engine | AdGuard Home, pinned (v1.0.3 at time of writing) | DNS, cache, filtering, query log |
| ESP32 firmware | ESP32_AdBlocker v5.1, unmodified | DNS, cache, filtering |
| Android app | Kotlin, `VpnService` | On-device DNS filtering |

Changes from the original stack:

- **Vite instead of Next.js.** The dashboard is a private LAN tool. Server rendering would add a Node.js service for no benefit.
- **No Redis.** Jobs use a PostgreSQL table with `FOR UPDATE SKIP LOCKED`.
- **No Prometheus/Grafana by default.** The API exposes `/metrics` for people who run them.

## 2.4 Site and central modes

Both use one image, selected by `NG_MODE`.

| | `site` | `central` |
|---|---|---|
| Talks to DNS nodes | Yes | Never |
| Holds devices and query data | Yes | No: node health and totals only |
| Owns | Local devices, networks, overrides | Shared profiles and rules |
| Needed for filtering | No | No |

**Precedence:** central profiles are read-only at a site. A site can add rules, and can override central ones only if the central profile allows it.

## 2.5 Main flows

### Policy change

1. An admin saves a change. The API stores it with a new policy revision and an audit entry in one transaction.
2. The worker compiles artifacts for each affected node.
3. Validation runs: size, parse errors, protected domains, sudden shrinkage or growth.
4. The reconciler reads each node's actual state, computes the difference and applies it.
5. It probes the node over DNS: one domain per category that must be blocked, and one that must resolve. It retries for up to 30 seconds, because AdGuard Home reports a list as loaded before enforcing it.
6. Pass: the revision is marked active. Fail: the previous artifact is re-applied and an alert is raised.

### Reconciliation

The reconciler runs on every change and every 5 minutes. It compares desired and actual state instead of replaying commands, so restarts and missed messages correct themselves. In AdGuard Home it manages only clients and lists whose names start with `ng:`. Custom filtering rules are replaced as a whole by that API, so any existing manual rules are imported when a node is adopted.

### Central synchronisation

1. A site is enrolled with a one-time code and pins the central server's Ed25519 public key.
2. It polls for the current bundle every 5 minutes, using an ETag.
3. It verifies the signature over the exact bytes received, then checks the site ID and that the version is higher than the last accepted one.
4. It applies the bundle through the normal policy flow.
5. It uploads health and hourly totals. No domains and no device names.

A rollback is published as a new, higher version with older content, so replaying an old bundle never works. If the central server is unreachable, the last accepted bundle stays in force.

## 2.6 Failure behaviour

| Failure | Result |
|---|---|
| Controller or database down | DNS unaffected. No policy changes or new statistics. |
| Central server down | Site fully functional locally |
| List source down or corrupt | Previous snapshot stays active, alert raised |
| One of two DNS nodes down | Clients use the other. Some see short delays while they fail over. |
| Only DNS node down | **Internet appears down for clients.** Expected on single-node homes and covered in the recovery guide. |
| Upstream DNS down | Second upstream used |
| ESP32 power loss | Restarts and restores its list from flash |

Never add an unfiltered public resolver as the "secondary DNS". Clients may use either server at any time, so filtering would become random.

## 2.7 Repository layout

```text
networkguard/
├── docs/
├── controller/
│   ├── networkguard/
│   │   ├── api/            HTTP routes
│   │   ├── policy/         profiles, assignment, precedence
│   │   ├── compiler/       parse, merge, validate, emit
│   │   ├── nodes/          adguard.py, esp32.py adapters
│   │   ├── central/        bundle signing and sync
│   │   └── worker/
│   ├── migrations/
│   └── tests/
├── dashboard/
├── android/
├── firmware/               build config and patches only, AGPL-3.0
├── policy/
│   ├── sources.toml
│   ├── profiles/
│   └── schema/             JSON Schemas shared by all platforms
├── deploy/                 home/ and office/ Compose files, scripts
└── tests/                  end-to-end DNS, hardware, load
```
