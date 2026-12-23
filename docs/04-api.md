# 4. API specification

FastAPI generates the full OpenAPI document. This page fixes the contract: resources, rules and the formats other platforms depend on.

## 4.1 Conventions

- Base path `/api/v1`, JSON, HTTPS only, UTC timestamps in ISO 8601, UUID identifiers.
- Lists use `?limit=` (default 50, max 200) and `?cursor=`.
- Updates require `If-Match` with the resource's ETag. A stale value returns `412`, so two admins cannot overwrite each other.
- `POST` accepts `Idempotency-Key`.
- Errors use `application/problem+json` (RFC 9457):

```json
{
  "type": "https://networkguard.invalid/errors/list-too-large",
  "title": "Compiled list exceeds the node's capacity",
  "status": 422,
  "detail": "271034 domains; the limit for esp32 nodes is 250000",
  "request_id": "01JFQ..."
}
```

## 4.2 Authentication and roles

| Caller | Method |
|---|---|
| Dashboard | Session cookie (`HttpOnly`, `Secure`, `SameSite=Strict`) plus CSRF header |
| Scripts | Bearer API token with scopes, stored hashed |
| Android app | Device token issued at enrolment |
| ESP32 | Secret in the list URL, limited to that node's list |
| Site to central | Site token issued at enrolment |

| Action | viewer | operator | admin | owner |
|---|---|---|---|---|
| See status and totals | Yes | Yes | Yes | Yes |
| See the query log | No | Yes | Yes | Yes |
| Pause, add rules, assign profiles | No | Yes | Yes | Yes |
| Edit profiles, networks, nodes, lists | No | No | Yes | Yes |
| Users, central link, restore | No | No | No | Yes |

## 4.3 Endpoints

### Session and users

| Method | Path | Purpose |
|---|---|---|
| POST | `/setup` | Create the first owner. Works once, needs the setup code from the server log. |
| POST | `/session` | Sign in |
| DELETE | `/session` | Sign out |
| GET, POST | `/users` | List, create |
| PATCH, DELETE | `/users/{id}` | Change role, remove |
| GET, POST | `/tokens` | List, create. The secret is shown once. |
| DELETE | `/tokens/{id}` | Revoke |

### Policy

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/profiles` | List, create |
| GET, PATCH, DELETE | `/profiles/{id}` | Deleting an assigned profile returns `409` |
| GET, POST | `/rules` | Custom rules, filter by `scope_type`, `scope_id`, `domain` |
| DELETE | `/rules/{id}` | Remove |
| GET, PUT | `/assignments` | Profile per device, group, network or site |
| POST | `/check` | Explain what happens to a domain for a device |
| GET | `/revisions` | Policy history |
| POST | `/revisions/{number}/restore` | Create a new revision with old content |

`POST /check` is the main support tool:

```json
{ "domain": "ads.example.com", "device_id": "5b0e..." }
```

```json
{
  "result": "blocked",
  "profile": "family",
  "assigned_by": "network:guest",
  "matched": { "kind": "list", "category": "baseline", "entry": "example.com" }
}
```

### Lists

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/list-sources` | List, add |
| PATCH, DELETE | `/list-sources/{id}` | Enable, change, remove |
| POST | `/list-sources/refresh` | Start an update, returns a job |
| GET | `/artifacts` | Compiled versions with size and checks |
| POST | `/artifacts/{id}/approve` | Accept a version held for its size change |
| POST | `/artifacts/{id}/activate` | Roll back to this version |

### Networks, devices, nodes

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/networks` | LAN/VLAN segments with CIDRs |
| PATCH, DELETE | `/networks/{id}` | |
| GET, POST | `/groups` | Device groups |
| PATCH, DELETE | `/groups/{id}` | |
| GET, POST | `/devices` | Known devices |
| GET | `/devices/unassigned` | Clients seen by a node but not registered |
| PATCH, DELETE | `/devices/{id}` | |
| POST | `/devices/{id}/pause` | `{"minutes": 30}`, from 1 to 1440 |
| DELETE | `/devices/{id}/pause` | Resume now |
| GET, POST | `/nodes` | Register an AdGuard Home or ESP32 node |
| GET, PATCH, DELETE | `/nodes/{id}` | Health, version, applied revision |
| POST | `/nodes/{id}/sync` | Reconcile now, returns a job |
| POST | `/nodes/{id}/test` | Run the block/resolve probe |

### Observability and operations

| Method | Path | Purpose |
|---|---|---|
| GET | `/stats/summary?range=24h` | Totals, block rate, top domains and devices |
| GET | `/stats/series?range=7d` | Hourly totals |
| GET | `/queries` | Query log, read live from AdGuard Home and not copied |
| GET | `/jobs/{id}` | Job state |
| GET | `/audit` | Admin actions |
| POST | `/backups` | Create an encrypted backup |
| GET | `/health/live`, `/health/ready` | No authentication, no detail |
| GET | `/metrics` | Prometheus format, localhost only |

## 4.4 Node-facing endpoints

### ESP32 list

`GET /l/{secret}` returns `text/plain` with an ETag. The path is short because the firmware limits URL length. Unknown secrets return `404`.

### Android

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/enroll` | Exchange a one-time code (QR) for a device token |
| GET | `/api/v1/agent/policy` | Signed policy, supports ETag |
| GET | `/api/v1/agent/lists/{sha256}` | Compiled list file |
| POST | `/api/v1/agent/report` | Version, applied revision and totals |

### Central

| Method | Path | Purpose |
|---|---|---|
| POST | `/central/v1/enroll` | One-time code to site token and public key |
| GET | `/central/v1/bundle` | Signed bundle, supports ETag |
| POST | `/central/v1/report` | Node health and hourly totals |

Bundle format. The signature covers the exact decoded bytes of `payload`, which avoids JSON canonicalisation problems:

```json
{
  "key_id": "2026-12",
  "alg": "Ed25519",
  "payload": "<base64 of the JSON below>",
  "signature": "<base64>"
}
```

```json
{
  "schema": 1,
  "site_id": "9f1c...",
  "version": 118,
  "issued_at": "2026-12-22T17:00:00Z",
  "profiles": [],
  "rules": []
}
```

## 4.5 Node adapter interface

Each DNS engine implements the same Python interface, so another engine (Pi-hole, for example) can be added without touching policy code.

```python
class NodeAdapter(Protocol):
    capabilities: Capabilities  # max_domains, per_client, safe_search, query_log

    async def health(self) -> NodeHealth: ...
    async def read_state(self) -> ActualState: ...
    async def apply(self, desired: DesiredState) -> ApplyResult: ...
    async def probe(self, blocked: str, allowed: str) -> ProbeResult: ...
    async def stats(self) -> NodeStats: ...
```

### AdGuard Home calls used

All are under `/control` with HTTP Basic authentication, on localhost or a private management network.

| Need | Endpoint |
|---|---|
| Health, version | `GET /status` |
| Clients | `GET /clients`, `POST /clients/add`, `/clients/update`, `/clients/delete` |
| Lists | `GET /filtering/status`, `POST /filtering/add_url`, `/filtering/set_url`, `/filtering/remove_url`, `/filtering/refresh` |
| Custom rules | `POST /filtering/set_rules` (replaces all) |
| Explain a decision | `GET /filtering/check_host` |
| Upstream DNS | `GET /dns_info`, `POST /dns_config` |
| Log and statistics | `GET /querylog`, `GET /stats` |

Version 1.0 removed several older endpoints, so third-party client libraries may be out of date. Contract tests run against the pinned version ([doc 9](09-testing.md)).
