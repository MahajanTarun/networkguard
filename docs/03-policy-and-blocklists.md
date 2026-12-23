# 3. Policy and blocklists

## 3.1 Profiles

| Category | Basic | Family | Strict |
|---|---|---|---|
| Ads, trackers | Yes | Yes | Yes |
| Malware, phishing | Yes | Yes | Yes |
| Adult content | No | Yes | Yes |
| Safe Search | No | Yes | Yes |
| Gambling | No | No | Yes |
| Known DoH/VPN/proxy services | No | No | Yes |
| Social media services | No | Optional | Optional |

"Custom" is a copy of any profile with its own switches. Ads, trackers and malware form the **baseline**: in version 1 they are switched on or off together for a device, not individually.

## 3.2 Policy document

This is the format shared by all platforms, with a JSON Schema in `policy/schema/`.

```json
{
  "schema": 1,
  "profile": "family",
  "revision": 42,
  "categories": {
    "baseline": true,
    "nsfw": true,
    "gambling": false,
    "bypass": false
  },
  "safe_search": true,
  "blocked_services": [],
  "rules": [
    { "action": "allow", "domain": "example.org", "subdomains": true },
    { "action": "block", "domain": "example.net", "subdomains": true }
  ]
}
```

Unknown fields are rejected, so a typing error cannot silently weaken a policy.

**Rule precedence:** device rule, then group, network, profile, blocklist. At the same level, allow beats block. The controller resolves this itself and sends each client only its final rules, because in AdGuard Home an allow rule always beats an ordinary block rule.

**Profile assignment:** device, then group, network, site default. The first match wins.

## 3.3 Measured list sizes

Downloaded and counted on 22 December 2026. "Merged" removes duplicates and any domain already covered by a listed parent. Lists change daily.

| List | Domains |
|---|---|
| HaGeZi Light | 103,021 |
| HaGeZi Normal | 196,906 |
| HaGeZi NSFW | 315,433 |
| HaGeZi Threat Intelligence mini | 125,188 |
| HaGeZi Gambling | 732,846 |
| HaGeZi DoH/VPN/proxy bypass | 15,466 |
| OISD NSFW small | 17,158 |
| OISD NSFW full | 365,871 |

| Merged combination | Domains | Fits ESP32 (about 288,000)? |
|---|---|---|
| Normal + HaGeZi NSFW | 510,864 | **No** |
| Normal + Threat mini | 295,331 | **No** |
| Light + OISD NSFW full | 467,527 | **No** |
| Light + Threat mini + OISD NSFW small | 239,555 | Yes |
| Normal + OISD NSFW small | 213,003 | Yes |
| Light + OISD NSFW small | 119,350 | Yes |

## 3.4 Sources per platform

| Category | Linux | ESP32 and older Android |
|---|---|---|
| Ads, trackers | HaGeZi Pro and Pop-Up Ads | HaGeZi Light |
| TV, streaming-stick and phone telemetry | HaGeZi Native Tracker lists for 9 brands | The same |
| Malware, phishing, scams | HaGeZi Threat medium and Fake | HaGeZi Threat mini |
| Adult content | HaGeZi NSFW, OISD NSFW full, StevenBlack porn, and search engines without Safe Search | OISD NSFW small |
| Gambling | HaGeZi Gambling | Not offered |
| Bypass | HaGeZi DoH/VPN/proxy bypass | Not offered |

The ESP32 adult list has about 3% as many entries as the Linux one. It aims at popular sites, so the difference in daily use should be smaller than that, but coverage **is** lower and the dashboard must say so.

## 3.5 Compiler

Built, in `controller/networkguard/compiler`. Sources and compiled lists are defined in `policy/sources.toml`.

```text
fetch -> parse -> normalise -> merge -> apply custom rules
      -> remove covered subdomains -> emit -> validate -> publish
```

- **Fetch:** HTTPS only, ETag, size limit, 3 attempts. Private and local addresses are refused, on redirects too. Incomplete downloads, empty files and error pages are refused, and the last good copy is used instead.
- **Parse:** hosts, plain domain, wildcard and `||domain^` formats. Rules that DNS cannot apply are skipped and counted.
- **Exceptions in a list** (`@@||domain^`) affect only that list. Otherwise an advertising list could unblock an adult site.
- **Normalise:** lower case, IDNA to ASCII, drop IP addresses and invalid names.
- **Reject** a list that is empty, blocks a protected domain (the controller, NTP servers, list sources, connectivity checks), or exceeds **250,000** domains on an ESP32.
- **Hold for approval** if more than 30% of the active list was added or removed. This compares content, not only size. The hold is skipped once after the sources of that list were edited, because a large change is then expected.
- **Keep** the last 5 good versions. A rollback stays in force: later versions are held until someone approves one.

The 250,000 limit leaves headroom below the firmware's capacity, because the firmware **cuts off** lists that do not fit. The compiler never truncates.

### Whole endings

`endings` in `policy/sources.toml` blocks every site under a top-level domain, on AdGuard Home targets only. The adult list uses `adult`, `porn`, `sex` and `xxx`. Only this setting can do that: an ending that appears inside a downloaded list is ignored, so a faulty list cannot block all of `.com`.

### Usage

From the repository root, with `controller` installed (`pip install ./controller`):

```bash
networkguard-compile build
```

`status` shows stored versions. `activate <list> <checksum>` approves a held version or rolls back. The exit code is 0 for success, 1 if a list was held or rejected (the old one stays in use), and 2 for a configuration error.

### Result on 23 December 2026

| Compiled list | Domains | Size |
|---|---|---|
| `adguard-baseline` | 489,529 | 10.7 MB |
| `adguard-nsfw` | 632,747, including 4 whole endings | 22.7 MB |
| `adguard-gambling` | 735,097 | 28.4 MB |
| `adguard-bypass` | 15,453 | 0.6 MB |
| `esp32-basic` | 224,754 | 5.0 MB |
| `esp32-family` | 241,445 | 5.3 MB |

AdGuard Home v1.0.3 loaded every rule. With all four lists it used about 920 MiB of memory, with a peak of 1,050 MiB. An earlier, smaller set of lists made the expected decision in 8,800 lookups; that test has not been repeated with this set. The ESP32 lists have not been loaded on a board yet.

`esp32-family` has under 9,000 domains to spare. When it outgrows the limit, new versions will be rejected and the last good one stays, so it will need a smaller source.

## 3.6 Output for AdGuard Home

AdGuard Home applies blocklists to every client, so optional categories are published as lists whose rules only match tagged clients:

| Published list | Rule form | Applies to |
|---|---|---|
| `ng:baseline` | `\|\|domain^` | Every client with filtering on |
| `ng:nsfw` | `\|\|domain^$ctag=user_child` | Clients tagged `user_child` |
| `ng:gambling` | `\|\|domain^$ctag=user_regular` | Clients tagged `user_regular` |
| `ng:bypass` | `\|\|domain^$ctag=user_admin` | Clients tagged `user_admin` |

AdGuard Home only accepts its own fixed tag names. Here they are just three on/off switches: `user_admin` does **not** mean an administrator. The dashboard shows the real category names, and AdGuard's own interface is not meant for daily use.

Other settings map to native features of each AdGuard client:

| Policy | AdGuard Home |
|---|---|
| Whole network or VLAN | Client identified by CIDR, for example `ng:net:guest` with `10.0.30.0/24` |
| One device | Client identified by its reserved IP |
| Safe Search | The client's `safe_search` |
| Social media services | The client's `blocked_services` |
| Device pause | The client's `filtering_enabled: false`, restored by the worker |
| Custom rules | `\|\|domain^$client='...'` and `@@\|\|domain^$client='...'` |

Every network must have a CIDR client. A device that matches no client has no tags and would receive only the baseline, so adult content would be **unblocked** for it.

**Tested in M0** with 1.36 million rules: several tags on one client work, and the narrowest CIDR wins. Results are in [decision 0001](decisions/0001-adguard-client-tags.md). Memory and latency still need confirming on the Ubuntu server. If they fail there, the fallback is one AdGuard Home instance per profile, each on its own IP address.

## 3.7 Output for ESP32

One file per appliance: blocked domains as `||domain^`, custom allows as `@@||domain^`. The stock firmware reads both, so the whole policy travels in one download.

Differences in the firmware that the compiler deals with:

- **The most specific rule wins**, while in AdGuard Home an allow always wins. The compiler removes blocks below an allowed domain, so both give the same result.
- **Names over 98 characters are left out**, because the firmware ignores them silently. This affected 7 names.
- **Whole endings cannot be blocked.** OISD also lists `.adult`, `.porn`, `.sex` and `.xxx`, which the firmware cannot match. Sites under them are blocked only if listed by name. AdGuard Home can block them: see `endings` below.

## 3.8 Licences

| Source | Licence |
|---|---|
| HaGeZi, OISD | GPL-3.0 |
| StevenBlack | MIT |

Each installation downloads and compiles lists itself. The project does not host or bundle compiled lists, which avoids redistributing GPL data and keeps lists current.
