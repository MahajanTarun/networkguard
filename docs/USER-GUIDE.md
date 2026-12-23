# User guide

NetworkGuard is a DNS server for your home. Devices ask it for the address of every site, and it refuses the ones on its blocklists. You control it with one settings file and a web dashboard (AdGuard Home). There is no phone app yet.

**Starting it changes nothing on your network.** Devices use it only after you point your router, or a single device, to it.

## 1. Try it on one computer

You need Docker running, and Python 3.12 or newer.

```bash
python3 -m pip install idna
```

```bash
./networkguard.sh start
```

The first start downloads the lists, starts the server, and checks that blocking really works. It then prints the dashboard address, <http://127.0.0.1:8053>. The user is `admin` and the password is in `data/home/password`.

| Command | What it does |
|---|---|
| `./networkguard.sh start` | Start, or apply changed settings |
| `./networkguard.sh update` | Get the newest lists |
| `./networkguard.sh status` | Is it running, and how much was blocked? |
| `./networkguard.sh check example.com` | Is this site blocked, and by which rule? |
| `./networkguard.sh stop` | Stop it |

In this trial no device uses it. `check` and the dashboard's **Filters > Custom filtering rules > Check the filtering** show what would happen.

## 2. Protect the whole home

Use a **Linux computer that is always on**, with about 2 GB of free memory. If it is off, devices that depend on it have no internet.

A Mac is fine for the trial, but often not for this step: Docker on a Mac may not pass on normal DNS traffic (UDP) or show which device is asking, and a sleeping Mac stops DNS for everyone.

> This step has been tested on a private Docker network, not yet on a real home network. Try it when nobody depends on the internet, and keep section 3 at hand.

1. On Ubuntu 24.04:

   ```bash
   sudo apt install docker.io python3-idna git
   ```

2. In the router, reserve a fixed address for the server, for example `192.168.1.10`.
3. Get this project onto the server. Copy `policy/home.example.toml` to `policy/home.toml` and set:

   ```toml
   listen = "192.168.1.10"
   port = 53
   ```

4. Run `sudo ./networkguard.sh start`.
5. Test one device first: set its DNS to `192.168.1.10` by hand and use it for a day.
6. In the router's **LAN** or **DHCP** settings, set DNS to `192.168.1.10`. Do not add a second DNS server such as `8.8.8.8`: devices would use it at random and see ads.
7. **IPv6:** many routers also hand out their own IPv6 DNS address, and devices that use it skip the filter. Turn off IPv6 DNS advertising (sometimes called RDNSS or DHCPv6 DNS) or, if there is no such setting, IPv6 on the LAN.
8. Reconnect each device to Wi-Fi.

If your internet provider's router has no DNS setting, either set DNS on each device, or connect your own router behind it. Never forward port 53 from the internet to the server.

To refresh the lists every night, run `sudo crontab -e` and add this line with your own path:

```
0 4 * * * /path/to/NetworkGuard/networkguard.sh update >/var/log/networkguard.log 2>&1
```

To open the dashboard from another computer, use an SSH tunnel: `ssh -L 8053:127.0.0.1:8053 user@192.168.1.10`.

## 3. Undo

Set the router's DNS back to automatic, reconnect the devices, then run `./networkguard.sh stop`. Always change the router first.

To remove everything, including the query log:

```bash
docker rm --force networkguard-dns && docker volume rm networkguard-work networkguard-conf
```

## 4. Profiles

Set `profile` for the home, and a different one for single devices, in `policy/home.toml`.

| | basic | family | strict | off |
|---|---|---|---|---|
| Ads, trackers, TV and phone telemetry | Yes | Yes | Yes | |
| Malware, phishing, scams | Yes | Yes | Yes | |
| Adult sites | | Yes | Yes | |
| Safe Search, YouTube Restricted Mode | | Yes | Yes | |
| Gambling | | | Yes | |
| VPN, proxy and other DNS services | | | Yes | |

YouTube Restricted Mode also hides comments and some harmless videos. Use `basic` for an adult's device if that is a nuisance.

**Something stopped working?** Run `check` with the site's name, or open **Query log** in the dashboard, then add the site to `allow` in `policy/home.toml` and run `start`.

## 5. What it blocks on each platform

| Platform | Result |
|---|---|
| Websites, and ads in mobile apps and games | Most are blocked |
| Samsung, LG, Roku, Fire TV, Android TV, Xiaomi, Huawei, Oppo, Vivo | Known ad and tracking addresses are blocked. Some home-screen banners remain |
| Airtel Xstream box | It is an Android TV device, so the same applies. Two Airtel tracking addresses are on the lists. Not tested on a real box |
| **YouTube video ads** | **Not blocked, on any device** |
| Ads inside Hotstar, Prime Video and similar streams | Mostly not blocked |
| Instagram, Facebook and X sponsored posts | Not blocked |

### Why not YouTube?

YouTube sends its ads from the same addresses as its videos. A DNS filter sees only the address, so it can block both or neither. This is true of Pi-hole, AdGuard Home, CleanBrowsing and every other DNS filter. What works instead:

- **Any device, including TVs:** YouTube Premium.
- **Computers:** a browser extension such as uBlock Origin, in Firefox.
- **Android phones:** Firefox with uBlock Origin, using the YouTube website.

### Adult and harmful sites

Four layers work together in `family` and `strict`:

1. About 630,000 listed adult sites, from three independent lists.
2. Every address ending in `.adult`, `.porn`, `.sex` or `.xxx`.
3. Cloudflare's family filter, which recognises many sites that are on no list. It receives the lookups that are not blocked locally.
4. Safe Search on Google, Bing, DuckDuckGo and others. Search engines without it are blocked.

No filter catches everything. It cannot see inside a site, so adult posts on Reddit, X or Telegram still appear unless you block the whole site with `block = ["reddit.com"]`. New sites appear daily.

## 6. Compared with a Private DNS setting

Services such as CleanBrowsing's `adult-filter-dns.cleanbrowsing.org` do the same basic job: they are DNS servers that refuse listed sites.

| | Private DNS service | NetworkGuard |
|---|---|---|
| Where it runs | The company's servers | A computer in your home |
| Covers | Each phone you set up | Every device on the network, including TVs |
| Works on mobile data | **Yes** | No, only at home |
| Setup | One setting | An always-on computer and a router change |
| If it fails | The company fixes it | You fix it |
| Adult sites | Yes | Yes |
| Ads and trackers | Depends on the service. CleanBrowsing's adult filter does not aim to block ads | Yes |
| Your own allow and block rules | Usually needs a paid plan | Yes |
| Different rules per device | Usually needs a paid plan | Yes |
| Who can see your lookups | The company | Your own log, plus Cloudflare for those not blocked |
| YouTube video ads | No | No |

**Using both:** a phone with Private DNS set to a named provider skips NetworkGuard, even at home. Keeping it that way is a good choice for a phone that leaves the house. To use NetworkGuard at home, set Private DNS to **Automatic** or **Off**, but the phone is then unfiltered on mobile data.

## 7. Limits and privacy

- Anyone who can change their device's DNS or use a VPN can go around the filter. `strict` makes this harder, not impossible. Blocking it properly needs firewall rules on the router.
- The dashboard's query log shows which device looked up which site. Tell the people in your home, and shorten or switch off the log under **Settings > General settings**.
