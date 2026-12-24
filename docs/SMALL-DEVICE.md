# Running on a small Linux device

For an old tablet, phone or board that runs Alpine Linux or postmarketOS (OpenRC) and has no Docker. Only ARMv7 is prepared so far.

It needs about 50 MB of memory, because it uses one compact list (about 241,000 sites) instead of four large ones (over 1.8 million). So:

- It misses more ads and trackers than the Docker version. Cloudflare's family filter still catches many adult sites that are not on the list.
- `strict` does not block gambling, VPN or proxy sites here.
- `basic` also blocks the listed adult sites.

**Do not use a device that sleeps.** While it sleeps, every device that depends on it has no internet. Keep it plugged in and switch standby off. A battery that is always charging can swell, so check it now and then.

## Install

1. On your computer, with Docker running, choose your settings in `policy/home.toml` and prepare the bundle:

   ```bash
   PYTHONPATH=controller python3 -m networkguard.home.device
   ```

   `listen` and the ports in `home.toml` are ignored here: the device answers DNS on port 53, to home network addresses only.

2. Install it. This asks for your sudo password on the device:

   ```bash
   ./deploy/small-device/deploy.sh user@192.168.1.16
   ```

3. Test from your computer:

   ```bash
   nslookup lgsmartad.com 192.168.1.16
   ```

   `0.0.0.0` means blocked. Then follow steps 5 to 8 of [Protect the whole home](USER-GUIDE.md#2-protect-the-whole-home) with the device's address.

## Everyday use

- **Dashboard:** `http://127.0.0.1:3000`, in a browser on the device itself. The user is `admin` and the password is in `data/device/home/password` on your computer.
- **New lists:** repeat steps 1 and 2. Changes made in the dashboard are kept.
- **Changed `home.toml`:** repeat them with `reset`, which replaces changes made in the dashboard: `deploy.sh user@address reset`.
- **Stop:** `sudo rc-service networkguard stop`. Change the router's DNS back first.
- **Remove:** stop it, then `sudo rc-update del networkguard` and delete `/etc/init.d/networkguard`, `/opt/networkguard` and `/var/lib/networkguard`.

It runs as root, because old kernels cannot give an ordinary program only the right to use port 53.

## Tested

On 24 December 2026, installed on a Galaxy Tab 3 (SM-T211, kernel 3.4, 819 MB) and asked over Wi-Fi: listed ad and adult sites were blocked, 11 everyday sites resolved, and it used 51 MB. The median answer took 22 ms, and none of 150 were lost. Crash recovery and updates were tested in an Alpine container only.
