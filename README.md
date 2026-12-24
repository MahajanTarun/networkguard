# NetworkGuard

Open-source ad, tracker, malware and adult-content filtering for home and office networks. One policy, three platforms: a Linux server, an ESP32-S3 appliance and Android devices.

**[Website](https://mahajantarun.github.io/networkguard/)** · **[User guide](docs/USER-GUIDE.md)**

## Quick start

With Docker running and Python 3.12 or newer:

```bash
python3 -m pip install idna
```

```bash
./networkguard.sh start
```

This starts a trial on your own computer, with a web dashboard. It does not touch your network until you [point your router to it](docs/USER-GUIDE.md#2-protect-the-whole-home).

## Status

Early development.

| Part | State |
|---|---|
| Blocklist compiler: 22 sources, checked and merged | Works |
| Home filter: profiles, per-device settings, Safe Search, dashboard | Works in tests. Not yet proven on a real home network |
| NetworkGuard's own controller and dashboard | Not started. The dashboard today is AdGuard Home's |
| ESP32-S3 appliance | Lists are built. Not tested on a board |
| Android app | Not started |
| Office and multi-site management | Not started |

## How it works

Devices ask NetworkGuard for the address of each site. Listed domains are refused and everything else is resolved normally. A controller manages profiles and lists, but filtering continues if the controller stops.

It does not block YouTube video ads or sponsored posts, and a determined user can bypass it. See [what DNS filtering cannot do](docs/01-requirements.md#16-what-dns-filtering-cannot-do).

## Documents

To use it, read the user guide. To work on it, start with the implementation plan.

| Document | Contents |
|---|---|
| [User guide](docs/USER-GUIDE.md) | Setup, profiles, what is blocked on each platform, undo |
| [Small Linux devices](docs/SMALL-DEVICE.md) | Old tablets and boards without Docker |
| [Implementation plan](docs/IMPLEMENTATION-PLAN.md) | Milestones, tasks, gates, risks, first steps |
| [1. Requirements](docs/01-requirements.md) | Scope, decisions, corrections, open questions |
| [2. Architecture](docs/02-architecture.md) | Components, flows, failure behaviour, repository layout |
| [3. Policy and blocklists](docs/03-policy-and-blocklists.md) | Profiles, measured list sizes, compiler |
| [4. API](docs/04-api.md) | Endpoints, roles, payloads, node adapters |
| [5. Database](docs/05-database-schema.md) | PostgreSQL schema and retention |
| [6. Linux deployment](docs/06-linux-deployment.md) | Home and office configurations, recovery |
| [7. ESP32 and Android](docs/07-esp32-and-android.md) | Hardware, provisioning, app design, distribution |
| [8. Security and privacy](docs/08-security-privacy.md) | Threats, bypass, logging rules |
| [9. Testing](docs/09-testing.md) | Test cases and pass criteria |

## Built on

[AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) (GPL-3.0), [ESP32_AdBlocker](https://github.com/s60sc/ESP32_AdBlocker) (AGPL-3.0), [HaGeZi DNS Blocklists](https://github.com/hagezi/dns-blocklists) (GPL-3.0), [OISD](https://oisd.nl) (GPL-3.0), [StevenBlack hosts](https://github.com/StevenBlack/hosts) (MIT) and [RethinkDNS](https://github.com/celzero/rethink-app) (Apache-2.0).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

NetworkGuard's own code is licensed under [Apache-2.0](LICENSE). The projects above keep their own licences, and any modified ESP32 firmware stays AGPL-3.0.

## Sources for platform rules

- [Google Play: Device and Network Abuse](https://support.google.com/googleplay/android-developer/answer/9888379)
- [Google Play: VpnService](https://support.google.com/googleplay/android-developer/answer/12564964)
- [Android developer verification](https://developer.android.com/developer-verification)
