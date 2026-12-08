# Paqet-Tunnel-Manager | [📄 فارسی](README.fa.md)

Management script for **paqet**: a raw socket, KCP-based tunnel designed for firewall/DPI bypass. Supports **Kharej (external) server** and **Iran client (entry point)** configurations.

Updates are only explained on Telegram.
Telegram Channel:
https://t.me/BehzadEa12

---
<p align="center">
  <img src="https://img.shields.io/badge/Version-1.3.0-blue?style=for-the-badge&logo=linux" alt="Version">
  <img src="https://img.shields.io/badge/Platform-Linux-orange?style=for-the-badge" alt="Platform">
  <img src="https://img.shields.io/github/stars/behzadea12/Paqet-Tunnel-Manager?style=for-the-badge&color=yellow" alt="Stars">
  <img src="https://img.shields.io/github/forks/behzadea12/Paqet-Tunnel-Manager?style=for-the-badge&color=green" alt="Forks">
</p>
## Table of Contents

* [Web panel](#web-panel)
* [Quick Start](#quick-start)
* [Installation Steps](#installation-steps)

  * [Step 1: Setup Server (Kharej – VPN Server)](#step-1-setup-server-kharej--vpn-server)
  * [Step 2: Setup Server (Iran – Client/Entry Point)](#step-2-setup-server-iran--cliententry-point)
* [Advanced Configuration (KCP Modes)](#advanced-configuration-kcp-modes)
* [Network Optimization (Optional)](#network-optimization-optional)
* [Included Tools](#included-tools)
* [Troubleshooting: Paqet Installation Issues](#troubleshooting-paqet-installation-issues)
* [Need Help](#%EF%B8%8F-need-help)
* [Requirements](#requirements)
* [Script Screenshots](#-script-screenshots)
* [License](#license)
* [Credits](#credits)

---

## Web panel

The GitHub bootstrap defaults to direct IPv4 HTTP when invoked without arguments. Use `--local-http` for SSH-only access. The installer checks the session API before printing the panel address. Open the setup guide on the dashboard to pair the hosts and test a TLS application through a configured TCP forward.

Install the Persian dashboard on a fresh Debian/Ubuntu system:

```bash
curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/bootstrap-web.sh -o bootstrap-web.sh && sudo bash bootstrap-web.sh
```

The bootstrap downloads the panel files from GitHub and installs the checksum-verified Paqet core on amd64 or arm64 if needed. From a local checkout, use `sudo bash install-web.sh`. It discovers existing Paqet services, provisions server and client tunnels individually or from a JSON batch, controls systemd services, edits KCP settings, and displays journal logs. See the [Persian installation guide](README.fa.md#پنل-وب-paqet) for SSH access, core installation and examples.

**Guided setup** detects the local interface, IPv4 address, and gateway MAC, proposes a free Paqet server port, and previews changes before provisioning. Export a connection file from the server and import it on the client to reuse the Paqet endpoint and transport settings. For a standard TCP forward, enter the service port and review the mapping. When the public IPv4 cannot be inferred, enter the reachable server address manually.

**Adaptive routing** keeps the same incoming listener and uses recent probes to pick a healthier or consistently faster path for new connections. If establishing the selected route fails, it can retry another route before forwarding user data. The optional `core/build-health.sh` builds a patched upstream Paqet executable that measures KCP request/reply timings. Install it as `/usr/local/bin/paqet-health` for native configuration validation and the KCP peer test. The `health.3` check also reports a conservative local MTU ceiling.

**Combined QUIC and HTTPS** runs both authenticated transports on the same port, using UDP and TCP, with a shared TLS certificate and separate access keys. On a QUIC-enabled installation, create the receiver and import its single connection file into an entry. The panel sets up both routes and defaults to adaptive selection. See the [two-host setup](README.fa.md#گیرندهٔ-ترکیبی-quic-و-https).

**Panel updates** are checked and installed with one click from the web interface. The panel lists recent commits from GitHub's main branch, verifies the selected revision again before installation, and restores its previous application files if installation fails. The update restarts the panel and may interrupt managed relay connections.

**Gaming DNS** provisions IPv4 DNS over UDP and TCP with expiring customer access and TLS passthrough for selected domains. An Iranian entry can authenticate customers and carry decisions and selected HTTPS connections over an existing Paqet TCP forward to a loopback-only overseas receiver. Time-limited plans, HTTPS IP registration links and an optional domain activity view are available. See [Gaming DNS setup](README.fa.md#dns-گیمینگ) for topology and ports.

**Gaming DNS resilience** coalesces identical lookups, refreshes popular cached answers, and uses bounded stale positive address answers during upstream interruptions. An optional second Paqet receiver provides failover for new DNS and HTTPS traffic. Per-route latency, outcomes, and cache counters are visible in the panel. See the [cache and backup route guide](README.fa.md#کش-و-مسیر-پشتیبان-dns).

**Client recovery** exports an encrypted bundle for one IPv4 Paqet client. On a replacement host, import it from the tunnel inventory, review the detected network and listener checks, and create a service pointed at the same overseas server. Keep the bundle and recovery phrase separately. DNS, firewall rules, and managed relay listeners are configured separately.

**Paths and monitoring** manages a TCP listener that can forward through an existing Paqet listener or through authenticated HTTP CONNECT over TLS. With `--with-quic` on both hosts, it can also forward through a TLS 1.3-authenticated QUIC receiver with one stream per TCP connection. It provides background application probes, a bounded comparison, failover for new connections, and monthly usage per managed route. A receiver uses a fixed loopback destination and can automatically issue a Let’s Encrypt certificate using Certbot. Point DNS at the receiver and allow the standalone HTTP-01 challenge on TCP port 80. The Certbot timer renews certificates, and the panel reloads them for new connections. The tunnel detail view offers MTU preflight, configuration history, paired checkpoints, staged KCP key rotation, and a sanitized diagnostics export.

## Quick Start

Run the script on **both servers** as **root**:

```bash
curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh -o paqet-manager.sh && sudo bash paqet-manager.sh
```

---

> **Old version (3.8)** – If you encounter issues with the new version, you can use this one:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/behzadea12/Paqet-Tunnel-Manager/main/paqet-manager3-8.sh)
```


Select **option 0**, then **option 1** to install prerequisites.

---

## Installation Steps

### Step 1: Setup Server (Kharej – VPN Server)

Run the script:

```bash
curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh -o paqet-manager.sh && sudo bash paqet-manager.sh
```

#### Configuration Steps

1. **Select option 2** (Kharej)
2. **Enter a service name** for the tunnel between the two servers (e.g. `fanland1`)
3. **Enter the listen port** (e.g. `443` or `8443`)
4. **Press Enter** to auto-generate the secret key
5. **Save the generated secret key**, then press **`Y`** to confirm and continue
6. **Select KCP mode**  (default: `fast`)
7. **conn value** → Number of KCP connections (e.g. `4`)
8. **MTU** → Default is `1350` (press Enter) or set manually (e.g. `1200`)
9. **Select encryption option** (default: `aes-128-gcm`)
10. **pcap sockbuf** → Press Enter to keep default
11. **transport tcpbuf** → Press Enter to keep default
12. **transport udpbuf** → Press Enter to keep default

---

### Step 2: Setup Server (Iran – Client/Entry Point)

#### Configuration Steps

1. **Select option 3** (Iran)
2. **Enter a service name** for the tunnel (e.g. `fanland`)
3. **Enter the Kharej server IP** (e.g. `65.109.206.29`)
4. **Enter the server port** used between the two servers (e.g. `443`)
5. **Enter the secret key** generated on the server side
6. **Select KCP mode** (default: `fast`)
7. **conn value** → Number of KCP connections (default: `1`)
8. **MTU** → Default is `1350` (press Enter)
9. **Select encryption option** (default: `aes-128-gcm`)
10. **pcap sockbuf** → Press Enter to keep default
11. **transport tcpbuf** → Press Enter to keep default
12. **transport udpbuf** → Press Enter to keep default
13. **Enter forward port(s)**
    Single: `333` — Multiple: `333,394,395`
14. **Select protocol for each port**
    * `1` tcp
    * `2` udp
    * `3` tcp/udp

---

**Update** (You can do this after setting up the tunnel — or before it, it doesn’t matter. If you already installed the tunnel with this core, you don’t need to reinstall the core again!):

**Installing the customized & optimized core:**

To install via URL:

Copy the link according to your server’s architecture:

For linux-amd64:

```bash

https://github.com/behzadea12/Paqet-Tunnel-Manager/releases/download/PaqetOptimized/paqet-linux-amd64-v2.2.0-optimize.tar.gz

```

For linux-arm64:

```bash

https://github.com/behzadea12/Paqet-Tunnel-Manager/releases/download/PaqetOptimized/paqet_linux_arm64-v2.2.0-optimize.tar.gz

```

Steps:

1. Enter/run the script:

```bash

curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh -o paqet-manager.sh && sudo bash paqet-manager.sh

```

2. Enter option **0** → (Install Paqet Binary / Manager)

3. Enter option **3** → (Download from custom URL)

4. Paste the link and press Enter — wait for the download to finish (duration depends on your server speed).

5. Go back to the main menu of the script → restart your service.  

   - If you have many services and want to restart all of them at once, go to option **5** and choose sub-option **10** (auto-restart all services).

---

**Important notice:**  

Anyone who tries to sell this version of my core/binary or my script is basically publicly announcing that they are using a **his mother bitch!**.  

Please don’t misuse it. Be human.

**Note:** The core/binary must be the **same version** on both the foreign server and the Iranian server.

---

## Advanced Configuration (KCP Modes)

In **Step 8 (Kharej server)** and **Step 9 (Iran server)**, you can choose different configuration modes.

### KCP Modes

0. **normal** – Normal speed, normal latency, low resource usage
1. **fast** – Balanced speed, low latency, normal resource usage
2. **fast2** – High speed, lower latency, moderate resource usage
3. **fast3** – Maximum speed, very low latency, high CPU usage
4. **manual** – Advanced manual configuration

> **Recommendation:**
> Based on feedback from current users, **option 1 (fast)** provides the best overall experience for most setups.
> If your **Iran server has network or resource limitations**, test different modes to determine which works best.
> If you have sufficient **experience and technical knowledge**, use **manual mode** to fully customize all settings.

---

## Network Optimization (Optional)

Run the script:

```bash
curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh -o paqet-manager.sh && sudo bash paqet-manager.sh
```

Select **option 7**, then choose one of the following:

1. **BBR** – TCP congestion control optimizer *(recommended for external servers)*
2. **DNS Finder** – Find the best DNS servers for Iran *(recommended for Iran servers)*
3. **Mirror Selector** – Find the fastest APT repository mirror *(recommended for Iran servers)*

---

## Included Tools

* **[BBR – TCP Congestion Control Optimizer](https://github.com/teddysun/across/)**
* **[IranDNSFinder – Finds and configures optimal DNS servers](https://github.com/alinezamifar/IranDNSFinder)**
* **[DetectUbuntuMirror – Selects the fastest APT mirror (Ubuntu/Debian only)](https://github.com/alinezamifar/DetectUbuntuMirror)**

---

## Troubleshooting: Paqet Installation Issues
If Paqet fails to install automatically during configuration
(e.g., you see **"Failed to install Paqet"** or the script gets stuck when adding a new config in **Server/Kharej** or **Client/Iran** mode), follow these steps:
---
### 1️⃣ Download / Binary Not Found
1. **Manually download the Paqet binary**
   Visit the official releases page:
   [https://github.com/hanselime/paqet/releases](https://github.com/hanselime/paqet/releases)
   * Choose the latest release.
   * Download the file matching your server architecture:
     * `paqet-linux-amd64-*.tar.gz` → x86_64 / amd64
     * `paqet-linux-arm64-*.tar.gz` → arm64
2. **Place the downloaded file in this folder:**
```bash
/root/paqet/
```
If the folder does not exist, create it first:

```bash
mkdir -p /root/paqet
```

3. **Run the manager script again**
The script will automatically detect the file inside `/root/paqet/`, extract it, and complete the installation:
```bash
curl -fsSL https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh -o paqet-manager.sh && sudo bash paqet-manager.sh
```

---

### 2️⃣ GLIBC_2.32 or GLIBC_2.34 Not Found
If the service fails with an error like:
```
/usr/local/bin/paqet: /lib/x86_64-linux-gnu/libc.so.6: version `GLIBC_2.34' not found
```
The pre-built Paqet binary requires a newer glibc than your system provides
(e.g., Ubuntu 18.04 or Debian 10).

#### Option A: Upgrade the OS
Upgrade to a distro with glibc 2.34+:
* Ubuntu 22.04 or newer
* Debian 12 or newer
Then reinstall Paqet using the manager (option 0).

#### Option B: Build Paqet from Source
Build Paqet directly on your current system so it uses your installed glibc:
```bash
apt install -y golang git
git clone https://github.com/hanselime/paqet.git && cd paqet
go build -o paqet ./cmd/paqet
sudo cp paqet /usr/local/bin/paqet
sudo chmod +x /usr/local/bin/paqet
```
Then start your Paqet service again from the manager:
List Services → Manage → Start
#### Option C: Use a Newer VPS
Deploy a VPS with a newer OS (e.g., Ubuntu 22.04) and install Paqet there.
---
### 3️⃣ bind: address already in use (Port Already in Use)
If Paqet fails with an error like:
```
failed to bind TCP socket on 0.0.0.0:8443: bind: address already in use
```
The port (e.g., 8443) is already being used by another program, or the same port was added twice in the forward list.
#### Fix 1: Check What Uses the Port
```bash
ss -tuln | grep 8443
```
or
```bash
lsof -i :8443
```
Stop the conflicting service or choose another port in the Paqet configuration.
#### Fix 2: Remove Duplicate Port
If a port appears twice in your forward list:
* Edit the configuration file:
```bash
nano /etc/paqet/your_config.yaml
```
* Under `forward:`, remove the duplicate `listen` entry for that port.
* Restart the service:
```bash
systemctl restart paqet-your_config
```
In newer script versions, duplicate ports are automatically removed.
---

## ⚠️ Need Help?

If you encounter any issues, contact me on Telegram:

**[@behzad_developer](https://t.me/behzad_developer)**

I am usually online and will assist you as soon as possible.

---

## Requirements

* Linux server (Ubuntu, Debian, CentOS, etc.)
* Root access
* `libpcap-dev`
* `iptables`
* `paqet`

---

## 📸 Script Screenshots

<details>
<summary>Main Menu</summary>
<br>
<img src="images/Main_Menu.png" width="800">
</details>

<details>
<summary>Install Paqet</summary>
<br>
<img src="images/Install_paqet.png" width="800">
</details>

<details>
<summary>List Services</summary>
<br>
<img src="images/List_Services.png" width="800">
</details>

<details>
<summary>Manage Service</summary>
<br>
<img src="images/Manage_Service.png" width="800">
</details>

<details>
<summary>Optimize Server</summary>
<br>
<img src="images/Optimize_Server.png" width="800">
</details>

---

## License

This project is licensed under the **MIT License**.

---

## 💖 Support / Donate

If you are using **Paqet-Tunnel-Manager** and want to support the development of this project, you can contribute via:

<summary>💰 Crypto</summary>
<br>

**Tron (TRC20):** `TFYnorJt5gvejLwR8XQdjep1krS9Zw8pz3`

**Ton:** `UQBXx5-u5Wzv58BUjIKtMGKG06Je0pGUO0sQ4HFh2Y_AOXgR`

**Tether:**

**Trc20**
`TFYnorJt5gvejLwR8XQdjep1krS9Zw8pz3`

**Ton**
`UQBXx5-u5Wzv58BUjIKtMGKG06Je0pGUO0sQ4HFh2Y_AOXgR`

**bep20**
`0x06B904248da14E20D3d33eb6Ab7Be282AA9e6fBe`


**Tron (TRC20):**
  `TFYnorJt5gvejLwR8XQdjep1krS9Zw8pz3`

<a href="https://nowpayments.io/donation?api_key=4e70f48c-0593-457b-a4eb-3ec56159a0a3" target="_blank" rel="noreferrer noopener">
    <img src="https://nowpayments.io/images/embeds/donation-button-black.svg" alt="Crypto donation button by NOWPayments">
</a>


> Any contribution, big or small, helps keep the project alive and motivates further development. 🙏

---

## Credits

* **[paqet](https://github.com/hanselime/paqet)** – Raw packet tunneling library by hanselime
