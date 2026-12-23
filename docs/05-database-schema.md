# 5. Database schema

PostgreSQL 17. One schema serves both `site` and `central` modes. Alembic migrations are the source of truth once coding starts; this is the starting point for migration 0001.

## 5.1 Design notes

- **Raw DNS queries are not stored here.** They stay in AdGuard Home with its own retention limit.
- `policy_revisions` keeps an immutable snapshot of each policy, which makes rollback and audit simple.
- `assignments` and `rules` point to a scope with one nullable column per scope type. Unlike a generic `scope_id`, this keeps real foreign keys.
- Node credentials are encrypted by the application with a key held outside the database. Tokens are stored only as hashes.

## 5.2 Relationships

```text
organizations 1─* sites 1─* networks 1─* devices *─1 device_groups
                    │                       └─* device_identifiers
                    ├─* nodes 1─* node_artifacts *─1 artifacts
                    ├─* policy_revisions
                    └─* jobs, stats_hourly, audit_log
profiles 1─* assignments ─> one of: device, group, network, site
rules ─> one of: device, group, network, profile
list_sources 1─* list_snapshots
```

## 5.3 DDL

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;   -- for the network overlap constraint

CREATE TABLE organizations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sites (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id      uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
    name                 text NOT NULL,
    kind                 text NOT NULL CHECK (kind IN ('home', 'office')),
    timezone             text NOT NULL DEFAULT 'UTC',
    -- central link: token/key as seen by whichever side stores the row
    central_url          text,
    central_public_key   bytea,
    site_token_hash      bytea UNIQUE,
    last_bundle_version  bigint NOT NULL DEFAULT 0,
    last_seen_at         timestamptz,
    created_at           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (organization_id, name)
);

CREATE TABLE users (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email          text NOT NULL,
    password_hash  text NOT NULL,              -- Argon2id
    totp_secret    bytea,                      -- encrypted
    disabled_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));

CREATE TABLE memberships (
    user_id          uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    organization_id  uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
    role             text NOT NULL CHECK (role IN ('owner', 'admin', 'operator', 'viewer')),
    PRIMARY KEY (user_id, organization_id)
);

CREATE TABLE sessions (
    token_hash  bytea PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);

CREATE TABLE api_tokens (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    name         text NOT NULL,
    token_hash   bytea NOT NULL UNIQUE,
    scopes       text[] NOT NULL,
    expires_at   timestamptz,
    last_used_at timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id   uuid NOT NULL REFERENCES organizations ON DELETE CASCADE,
    slug              text NOT NULL CHECK (slug ~ '^[a-z0-9-]{1,40}$'),
    name              text NOT NULL,
    baseline          boolean NOT NULL DEFAULT true,
    nsfw              boolean NOT NULL DEFAULT false,
    gambling          boolean NOT NULL DEFAULT false,
    bypass            boolean NOT NULL DEFAULT false,
    safe_search       boolean NOT NULL DEFAULT false,
    blocked_services  text[] NOT NULL DEFAULT '{}',
    managed_centrally boolean NOT NULL DEFAULT false,
    allow_override    boolean NOT NULL DEFAULT true,
    version           integer NOT NULL DEFAULT 1,     -- used for ETag / If-Match
    updated_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (organization_id, slug)
);

CREATE TABLE networks (
    id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id  uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    name     text NOT NULL,
    vlan_id  integer CHECK (vlan_id BETWEEN 1 AND 4094),
    UNIQUE (site_id, name)
);

CREATE TABLE network_cidrs (
    site_id     uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    network_id  uuid NOT NULL REFERENCES networks ON DELETE CASCADE,
    cidr        cidr NOT NULL,
    PRIMARY KEY (network_id, cidr),
    -- one site cannot have overlapping networks
    EXCLUDE USING gist (site_id WITH =, cidr inet_ops WITH &&)
);

CREATE TABLE device_groups (
    id       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id  uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    name     text NOT NULL,
    UNIQUE (site_id, name)
);

CREATE TABLE devices (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id       uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    network_id    uuid REFERENCES networks ON DELETE SET NULL,
    group_id      uuid REFERENCES device_groups ON DELETE SET NULL,
    name          text NOT NULL,
    kind          text NOT NULL DEFAULT 'other'
                  CHECK (kind IN ('phone', 'tablet', 'tv', 'laptop', 'pc', 'iot', 'other')),
    agent_token_hash bytea UNIQUE,             -- set when the Android app is enrolled
    paused_until  timestamptz,
    last_seen_at  timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (site_id, name)
);

CREATE TABLE device_identifiers (
    site_id    uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    device_id  uuid NOT NULL REFERENCES devices ON DELETE CASCADE,
    kind       text NOT NULL CHECK (kind IN ('ip', 'mac', 'client_id')),
    value      text NOT NULL,
    PRIMARY KEY (site_id, kind, value)
);

CREATE TABLE assignments (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id  uuid NOT NULL REFERENCES profiles ON DELETE RESTRICT,
    device_id   uuid UNIQUE REFERENCES devices ON DELETE CASCADE,
    group_id    uuid UNIQUE REFERENCES device_groups ON DELETE CASCADE,
    network_id  uuid UNIQUE REFERENCES networks ON DELETE CASCADE,
    site_id     uuid UNIQUE REFERENCES sites ON DELETE CASCADE,   -- site default
    CHECK (num_nonnulls(device_id, group_id, network_id, site_id) = 1)
);

CREATE TABLE rules (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    action              text NOT NULL CHECK (action IN ('allow', 'block')),
    domain              text NOT NULL CHECK (domain = lower(domain) AND length(domain) <= 253),
    include_subdomains  boolean NOT NULL DEFAULT true,
    device_id           uuid REFERENCES devices ON DELETE CASCADE,
    group_id            uuid REFERENCES device_groups ON DELETE CASCADE,
    network_id          uuid REFERENCES networks ON DELETE CASCADE,
    profile_id          uuid REFERENCES profiles ON DELETE CASCADE,
    note                text,
    expires_at          timestamptz,
    created_by          uuid REFERENCES users ON DELETE SET NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CHECK (num_nonnulls(device_id, group_id, network_id, profile_id) = 1),
    UNIQUE NULLS NOT DISTINCT (domain, device_id, group_id, network_id, profile_id)
);

CREATE TABLE policy_revisions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id     uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    number      bigint NOT NULL,
    content     jsonb NOT NULL,
    origin      text NOT NULL CHECK (origin IN ('local', 'central', 'restore')),
    created_by  uuid REFERENCES users ON DELETE SET NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (site_id, number)
);

CREATE TABLE list_sources (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name         text NOT NULL UNIQUE,
    url          text NOT NULL CHECK (url LIKE 'https://%'),
    category     text NOT NULL CHECK (category IN ('baseline', 'nsfw', 'gambling', 'bypass')),
    tier         text NOT NULL CHECK (tier IN ('full', 'compact')),   -- compact = ESP32
    license      text NOT NULL,
    enabled      boolean NOT NULL DEFAULT true,
    etag         text,
    checked_at   timestamptz,
    last_error   text
);

CREATE TABLE list_snapshots (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id     uuid NOT NULL REFERENCES list_sources ON DELETE CASCADE,
    sha256        bytea NOT NULL,
    domain_count  integer NOT NULL,
    skipped_count integer NOT NULL DEFAULT 0,
    file_path     text NOT NULL,
    fetched_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, sha256)
);

CREATE TABLE nodes (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id           uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    name              text NOT NULL,
    kind              text NOT NULL CHECK (kind IN ('adguard', 'esp32')),
    base_url          text NOT NULL,
    credentials       bytea,                   -- encrypted
    list_secret_hash  bytea UNIQUE,            -- ESP32 list URL
    profile_id        uuid REFERENCES profiles ON DELETE RESTRICT,
    max_domains       integer,
    engine_version    text,
    status            text NOT NULL DEFAULT 'new'
                      CHECK (status IN ('new', 'ok', 'degraded', 'offline')),
    applied_revision  bigint,
    last_seen_at      timestamptz,
    UNIQUE (site_id, name),
    -- an ESP32 enforces exactly one profile and has a hard size limit
    CHECK (kind <> 'esp32' OR (profile_id IS NOT NULL AND max_domains IS NOT NULL))
);

CREATE TABLE artifacts (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id       uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    target        text NOT NULL,               -- e.g. adguard:nsfw, esp32:<node>, android:family
    sha256        bytea NOT NULL,
    domain_count  integer NOT NULL,
    size_bytes    bigint NOT NULL,
    file_path     text NOT NULL,
    state         text NOT NULL CHECK (state IN ('held', 'ready', 'active', 'retired', 'rejected')),
    report        jsonb NOT NULL DEFAULT '{}',
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX artifacts_one_active ON artifacts (site_id, target) WHERE state = 'active';

CREATE TABLE node_artifacts (
    node_id      uuid NOT NULL REFERENCES nodes ON DELETE CASCADE,
    artifact_id  uuid NOT NULL REFERENCES artifacts ON DELETE CASCADE,
    applied_at   timestamptz NOT NULL DEFAULT now(),
    probe_ok     boolean,
    PRIMARY KEY (node_id, artifact_id)
);

CREATE TABLE jobs (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    site_id      uuid REFERENCES sites ON DELETE CASCADE,
    kind         text NOT NULL,
    payload      jsonb NOT NULL DEFAULT '{}',
    state        text NOT NULL DEFAULT 'queued'
                 CHECK (state IN ('queued', 'running', 'done', 'failed')),
    attempts     integer NOT NULL DEFAULT 0,
    run_after    timestamptz NOT NULL DEFAULT now(),
    locked_until timestamptz,                  -- a crashed worker's job becomes free again
    error        text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz
);
CREATE INDEX jobs_ready ON jobs (run_after) WHERE state = 'queued';

CREATE TABLE stats_hourly (
    node_id    uuid NOT NULL REFERENCES nodes ON DELETE CASCADE,
    hour       timestamptz NOT NULL,
    queries    bigint NOT NULL,
    blocked    bigint NOT NULL,
    avg_ms     real,
    PRIMARY KEY (node_id, hour)
);

CREATE TABLE enrollment_codes (
    code_hash   bytea PRIMARY KEY,
    site_id     uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    purpose     text NOT NULL CHECK (purpose IN ('android', 'site')),
    device_id   uuid REFERENCES devices ON DELETE CASCADE,
    expires_at  timestamptz NOT NULL,
    used_at     timestamptz
);

CREATE TABLE audit_log (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    site_id     uuid REFERENCES sites ON DELETE SET NULL,
    actor       text NOT NULL,                 -- kept as text so it survives user deletion
    action      text NOT NULL,
    object_type text NOT NULL,
    object_id   text,
    detail      jsonb NOT NULL DEFAULT '{}',   -- never contains secrets
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_time ON audit_log (site_id, created_at DESC);
```

This DDL was run successfully on PostgreSQL 17, and the overlap, ESP32 and single-scope constraints were confirmed to reject bad rows.

## 5.4 Retention

| Data | Kept for |
|---|---|
| Hourly statistics | 13 months |
| Audit log | 12 months |
| Finished jobs | 14 days |
| Artifacts and list snapshots | Last 5 good per target or source |
| Raw DNS queries | In AdGuard Home only: 24 hours at home, 7 days in an office |
