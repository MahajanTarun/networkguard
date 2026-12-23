# 6. Linux deployment

For Ubuntu Server 24.04 LTS with Docker Engine and Compose v2.

## 6.1 Sizing

Starting points, to be replaced by the M0 and M7 measurements:

| Deployment | Hardware |
|---|---|
| Home | Existing server or mini PC, 2 cores, 4 GB RAM, 20 GB disk |
| Office, 50 to 200 devices | Two separate machines, each 4 cores, 8 GB RAM, 50 GB SSD |

AdGuard Home used up to about 1.1 GB while replacing a list in testing, so reserve at least 1.5 GB for it.

Both office machines should be on a UPS.

## 6.2 Ports

| Port | Service | Reachable from |
|---|---|---|
| 53 TCP/UDP | AdGuard Home | LAN and VLANs |
| 443 TCP | Caddy: dashboard, API, lists | LAN, or only the management VLAN in an office |
| 853 TCP | DNS-over-TLS, optional | LAN |
| 3000 TCP | AdGuard Home interface | Localhost, or the management address in an office |
| 8080 TCP | Controller API | Localhost |
| 5432 TCP | PostgreSQL | Localhost |

**Never forward any of these ports from the internet.** Open DNS resolvers are found by scanners and abused for attacks.

## 6.3 Home: Compose file

`deploy/home/compose.yaml`:

```yaml
name: networkguard

services:
  adguard:
    image: adguard/adguardhome:v1.0.3
    restart: unless-stopped
    network_mode: host
    volumes:
      - ./data/adguard/work:/opt/adguardhome/work
      - ./data/adguard/conf:/opt/adguardhome/conf

  db:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: networkguard
      POSTGRES_USER: networkguard
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets: [db_password]
    ports: ["127.0.0.1:5432:5432"]
    volumes:
      - ./data/postgres:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U networkguard"]
      interval: 10s
      timeout: 3s
      retries: 5

  api: &controller
    image: ${NG_IMAGE:?set NG_IMAGE in .env}
    command: ["api", "--host", "127.0.0.1", "--port", "8080"]
    restart: unless-stopped
    network_mode: host
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    environment:
      NG_MODE: site
      NG_DB_HOST: 127.0.0.1
      NG_DB_PASSWORD_FILE: /run/secrets/db_password
      NG_MASTER_KEY_FILE: /run/secrets/master_key
      NG_PUBLIC_URL: https://${NG_IP:?set NG_IP in .env}
    secrets: [db_password, master_key]
    volumes:
      - ./data/lists:/var/lib/networkguard/lists
    depends_on:
      db: { condition: service_healthy }

  worker:
    <<: *controller
    command: ["worker"]

  caddy:
    image: caddy:2-alpine
    restart: unless-stopped
    network_mode: host
    environment:
      NG_IP: ${NG_IP}
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - ./data/dashboard:/srv:ro
      - ./data/caddy:/data

secrets:
  db_password: { file: ./secrets/db_password }
  master_key: { file: ./secrets/master_key }
```

`deploy/home/Caddyfile`:

```caddyfile
{
	# clients that connect by IP address send no server name
	default_sni {$NG_IP}
}

https://{$NG_IP}, https://networkguard.home.arpa {
	tls internal

	handle /api/* {
		reverse_proxy 127.0.0.1:8080
	}
	handle /l/* {
		reverse_proxy 127.0.0.1:8080
	}
	handle {
		root * /srv
		try_files {path} /index.html
		file_server
	}
	header {
		X-Content-Type-Options nosniff
		X-Frame-Options DENY
		Referrer-Policy no-referrer
	}
}
```

Host networking lets AdGuard Home see real client addresses, which per-device policy needs. It also keeps the internal services on localhost instead of ports published through Docker, which bypass `ufw`.

## 6.4 Home: installation

`deploy/scripts/install.sh` will automate these steps. It must be safe to run twice and must stop, not overwrite, if it finds an existing DNS server.

1. Give the server a reserved address on the router, for example `192.168.1.10`.
2. Check port 53:

   ```bash
   sudo ss -lntup 'sport = :53'
   ```

3. If `systemd-resolved` holds it, turn off only its stub listener:

   ```bash
   sudo mkdir -p /etc/systemd/resolved.conf.d
   ```

   ```bash
   printf '[Resolve]\nDNS=9.9.9.9 1.1.1.1\nDNSStubListener=no\n' | sudo tee /etc/systemd/resolved.conf.d/networkguard.conf
   ```

   ```bash
   sudo ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf && sudo systemctl restart systemd-resolved
   ```

   The server itself keeps using external DNS, so it can still download updates and lists when AdGuard Home is stopped.
4. Create `.env` (`NG_IP`, `NG_IMAGE`) and the two secret files, readable only by root.
5. Start the stack. The installer completes AdGuard Home's first-run setup through `/control/install/configure`, with a random password and the interface bound to `127.0.0.1:3000`. Until that finishes the setup page is open on the LAN, so it must run immediately. The installer also raises AdGuard's default rate limit, which is 20 queries per second shared by each /24 network: set `ratelimit` to 0 on a LAN-only server.
6. Open `https://<NG_IP>`, install the Caddy root certificate on the admin device, and create the owner account.
7. Test **one** device by setting its DNS by hand. Use it for a day.
8. Change the router's DHCP DNS to the server address. Leave the secondary DNS empty, or set it to a second filtered node.
9. Handle IPv6: turn off the router's IPv6 DNS advertisement, or advertise the server's own stable IPv6 address.

**Undo:** set the router's DHCP DNS back to automatic. Devices recover when they renew their lease or reconnect. Print this step and keep it near the router.

## 6.5 Office

```text
             Firewall / router (DHCP per VLAN)
                          |
                    Managed switch
     +------------+-------+------+--------------+
  VLAN 10      VLAN 20        VLAN 30        VLAN 40
  Management   Employees      Guest Wi-Fi    IT
  Basic        Strict         Family         Custom

  dns-1 10.0.10.11 (AdGuard Home + controller)
  dns-2 10.0.10.12 (AdGuard Home only)
```

Differences from home:

| Topic | Office |
|---|---|
| DNS nodes | Two, on separate machines. DHCP hands out both. Both get identical policy. |
| Controller | On `dns-1` only. If it fails, both nodes keep filtering. |
| Node management | `dns-2` binds its AdGuard interface to its management address. The firewall allows only `dns-1` to reach it, through an SSH or WireGuard tunnel because that API is plain HTTP. |
| Dashboard | Reachable from the management VLAN only |
| VLANs | Route DNS directly to the nodes. If the firewall proxies DNS, every client looks like the firewall and per-VLAN policy fails. |
| Clocks | Both nodes use NTP |

`deploy/office/compose.dns-2.yaml`:

```yaml
name: networkguard-dns

services:
  adguard:
    image: adguard/adguardhome:v1.0.3
    restart: unless-stopped
    network_mode: host
    volumes:
      - ./data/adguard/work:/opt/adguardhome/work
      - ./data/adguard/conf:/opt/adguardhome/conf
```

### Firewall policy

Apply to VLANs the organisation controls, after the DNS service has proved stable:

| Order | Rule | Purpose |
|---|---|---|
| 1 | Allow client VLANs to both nodes on 53 (and 853 if used) | Normal DNS |
| 2 | Allow the nodes to their upstream DNS servers | Resolution |
| 3 | Block client VLANs to any other address on 53 and 853 | Stops simple bypass |
| 4 | Block client VLANs to the management VLAN except rule 1 | Protects administration |

DNS-over-HTTPS shares port 443 with normal web traffic. Use the `bypass` category and browser policy on managed computers.

## 6.6 Upstream DNS

Default to encrypted Quad9 and Cloudflare. Offices with internal names (Active Directory, for example) need conditional forwarding for those zones, and this must be configured **before** switching DHCP, or internal logins will fail.

## 6.7 Updates, backup, recovery

- **Updates:** versions are pinned. Update `dns-2`, run the probe, wait a day, then update `dns-1`. Homes take a backup first.
- **Backup:** nightly `pg_dump`, AdGuard configuration, Caddy data and settings, encrypted with `age`. Keep a copy off the machine. Store the master key separately, because a backup without it cannot decrypt node credentials.
- **Restore test:** once per release, on a clean machine.

| Problem | First action |
|---|---|
| "The internet is down" | On one device, set DNS to `9.9.9.9`. If that works, the DNS node is at fault. |
| One site is broken | Use `POST /check` or the dashboard's Check tool, then add an allow rule |
| Many sites broke after an update | Activate the previous artifact |
| Server is dead | Undo the router's DHCP setting, then restore |
