# 8. Security and privacy

DNS history reveals health, religion, relationships and work. Whoever controls this system can also redirect or break every device on the network. It must be treated accordingly.

## 8.1 Main threats and controls

| Threat | Control |
|---|---|
| DNS server exposed to the internet | Bind to LAN addresses, private client ranges only, installer checks, no port forwarding |
| Attacker on the LAN reaches administration | HTTPS, sign-in required, internal services on localhost, office management VLAN |
| Password guessing | Argon2id, rate limits, optional TOTP |
| Malicious website attacks the dashboard | CSRF token, `SameSite=Strict`, Host header check, content security policy |
| Hijacked blocklist blocks everything or unblocks threats | HTTPS, size-change hold, protected domains, probe, rollback |
| List URL used to probe the internal network (SSRF) | HTTPS only, reject private and loopback addresses after DNS resolution, on every redirect too |
| Compromised central server | Can change shared profiles, but gets no device names or queries and cannot run commands at a site |
| Replayed or altered central policy | Ed25519 signature, site ID, increasing version |
| Stolen database backup | Encrypted backup, encrypted node credentials, separate master key |
| ESP32 password seen on the LAN | Unique password per device, trusted or management VLAN. A known limit of stock firmware. |
| Supply-chain attack | Pinned image digests and dependencies, automated scanning, signed releases |

## 8.2 Bypass

| Method | Home | Managed office |
|---|---|---|
| DNS set by hand | Block or redirect port 53 where the router allows | Firewall |
| DNS-over-TLS | Block port 853 | Firewall |
| DNS-over-HTTPS | `bypass` category | `bypass` category plus browser policy |
| VPN app | Device parental controls | Device management |
| Mobile data | Android app | Android app or device management |
| IPv6 DNS | Turn off the advertisement or filter it | Same, checked per VLAN |

A determined user with control of their own device can get around DNS filtering. Do not claim otherwise.

## 8.3 Privacy rules

1. Query logging can be turned off, for everyone or per device.
2. Raw queries stay on the site's AdGuard Home node and expire automatically.
3. The central server receives totals only.
4. The viewer role cannot see queries. Every time someone opens the query log, it is written to the audit log.
5. No telemetry to the project. An update check, if added, is opt-in.
6. AdGuard's own Safe Browsing and Parental services stay **off** by default, because they send partial domain hashes to AdGuard's servers. Our lists work locally.

## 8.4 Office use

Before turning on per-device logs, an office should tell people what is logged, why, for how long and who can see it, and offer a contact for wrongly blocked sites. We will provide a notice template. In India, the organisation should check its duties under the Digital Personal Data Protection Act with a qualified adviser. This document is not legal advice.

## 8.5 Release checklist

- [ ] Port scan from the internet finds nothing
- [ ] Port scan from a guest VLAN finds only DNS
- [ ] Every endpoint tested with each role and with no sign-in
- [ ] SSRF and CSRF tests pass
- [ ] No secrets in logs, audit entries, images or the repository
- [ ] Dependency and image scan has no unresolved critical issue
- [ ] `SECURITY.md` explains how to report a vulnerability privately
