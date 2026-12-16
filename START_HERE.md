# DriveFix: team guide (read this first, it is all you need)

Repository: https://github.com/chafiesfgit/drivefix

DriveFix is finished: a web frontend and six microservices (S1 to S6) behind a gateway, a registry and a message broker.
On **project day** (WAMS), every service runs on its **own PC**, and the six PCs work together as one system.
This file tells you exactly what to do. If something is not written here, ask the leader once, in the group.

---

## 1. Who does what

**Leader: Ahmed Chafie Sifi.** The leader decides, runs the platform machine, starts the demo and answers every question about the project.
Everyone else follows this guide and only runs their own service.

| Machine | Runs                                                                                                           | Port | Person            |
| ------- | -------------------------------------------------------------------------------------------------------------- | ---- | ----------------- |
| PC 1    | **Platform** (Consul, Traefik, RabbitMQ, PostgreSQL, Redis, Prometheus, Grafana) ,Frontend **and S1 Identity** | 4001 | Ahmed Chafie Sifi |
| PC 2    | S2 Parts                                                                                                       | 4002 | Soumia Guerd      |
| PC 3    | S3 Mechanic                                                                                                    | 4003 | Abderzzak Lamari  |
| PC 4    | S4 Towing                                                                                                      | 4004 | Mohamed Abdelhak  |
| PC 5    | S5 Payment                                                                                                     | 4005 | Kenza Bentarzi    |
| PC 6    | S6 Notification and its worker                                                                                 | 4006 | Aicha Loubar      |

No PC runs everything: the platform and S1 share the leader's PC, every other service is alone on its PC.

---

## 2. Prepare your PC (once, about 30 minutes, at home)

You need Windows 10 or 11 and an internet connection.

1. Install **Git**: https://git-scm.com/download/win
2. Install **Docker Desktop**: https://www.docker.com/products/docker-desktop . Start it and wait until it says "Engine running". If Windows asks to enable WSL 2 or to restart, accept.
3. Open **PowerShell** and check:
   ```powershell
   git --version
   docker --version
   docker run --rm hello-world        # must print "Hello from Docker!"
   ```
4. Get the project:
   ```powershell
   git clone https://github.com/chafiesfgit/drivefix.git
   cd drivefix
   ```
   If the leader later says "update", run `git pull` in this folder, then start your service again (section 5, step 4).
5. Build your service image once, so the project day is fast. Replace `s2-parts` by your service name from the table in section 3.
   First copy the settings file (section 5, step 2), then:
   ```powershell
   docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env build s2-parts
   ```
   The first build downloads Python and the libraries: it can take 5 to 10 minutes.

Done when: `docker run --rm hello-world` works and the build finishes without an error.

---

## 3. Your service

| Service         | Docker name                       | Port | Folder                      |
| --------------- | --------------------------------- | ---- | --------------------------- |
| S1 Identity     | `s1-identity`                     | 4001 | `services/s1-identity/`     |
| S2 Parts        | `s2-parts`                        | 4002 | `services/s2-parts/`        |
| S3 Mechanic     | `s3-mechanic`                     | 4003 | `services/s3-mechanic/`     |
| S4 Towing       | `s4-towing`                       | 4004 | `services/s4-towing/`       |
| S5 Payment      | `s5-payment`                      | 4005 | `services/s5-payment/`      |
| S6 Notification | `s6-notification` and `s6-worker` | 4006 | `services/s6-notification/` |

---

## 4. Dry run (one day before project day)

All six people, same Wi-Fi network (a phone hotspot also works). Never use a university Wi-Fi that isolates devices:
the PCs must be able to reach each other.

1. **Everybody:** find your IPv4 address and send it to the leader in the group.
   ```powershell
   ipconfig        # look for "IPv4 Address" of the Wi-Fi adapter, for example 192.168.1.23
   ```
2. **Leader:** writes the final `.env` content (section 5, step 2) with every address and sends it to the group.
3. **Everybody:** follow section 5. The leader starts the platform first, then the others start their service.
4. **Leader:** runs the check (section 6). All six services must be listed and healthy.

If the dry run works, project day is the same thing again. Do not change anything after a successful dry run.

---

## 4b. Run the whole project on one PC (alone, no friends needed)

Use this to see everything working on your own machine: platform, the six services, the S6 worker and the frontend. It needs only Docker Desktop and Node.js.

1. Start the platform and all services (14 containers). First run takes several minutes:
   ```powershell
   cd drivefix
   docker compose -f infra/docker-compose.yml up --build -d
   docker compose -f infra/docker-compose.yml ps
   ```
   Done when every container is `running` (the services show `healthy` after about a minute). Check Consul: http://localhost:8500 lists six services.
2. Point the frontend at the gateway and start it:
   ```powershell
   cd frontend
   copy ..\infra\frontend-gateway.env.example .env.local
   npm install
   npm run dev
   ```
   Open http://localhost:5173.
3. One-time codes (OTP) are random. Read them in the S1 logs:
   ```powershell
   docker compose -f infra/docker-compose.yml logs -f s1-identity
   ```
4. Other pages: Traefik http://localhost:8081, RabbitMQ http://localhost:15672 (`drivefix` / `drivefix`), Prometheus http://localhost:9090, Grafana http://localhost:3000.
5. Stop (data is kept): `docker compose -f infra/docker-compose.yml stop`. Start again: `docker compose -f infra/docker-compose.yml start`. Warning: `down` then `up`, or a rebuild (`up --build`), resets most data to the demo data, and `down -v` erases everything.

---

## 5. Project day: what you run

### Step 1: network and power
- Same network as the others. Plug the charger in. Turn off sleep: Settings, System, Power, "Screen and sleep": Never.
- Start Docker Desktop and wait for "Engine running".

### Step 2: the settings file
In the repository folder:
```powershell
Copy-Item infra\multi-server\.env.example infra\multi-server\.env
notepad infra\multi-server\.env
```
The leader sends the exact content. **Everything is identical on every PC except one line: `HOST_IP`, which is your own IPv4 address.**
Do not change `JWT_SECRET`, `SERVICE_KEY` or any other secret: a different secret means every request is refused (error 401).

The content looks like this (the leader fills the real addresses; the leader's address is `PLATFORM_IP` and `S1_HOST`):
```
HOST_IP=<your own address>
PLATFORM_IP=<leader address>
S1_HOST=<leader address>
S2_HOST=<PC 2 address>
S3_HOST=<PC 3 address>
S4_HOST=<PC 4 address>
S5_HOST=<PC 5 address>
S6_HOST=<PC 6 address>
```

### Step 3: open your port in the Windows firewall
PowerShell **as administrator** (right click, "Run as administrator"). Use your own port from section 3:
```powershell
New-NetFirewallRule -DisplayName "DriveFix service" -Direction Inbound -Protocol TCP -LocalPort 4002 -Action Allow
```
The leader opens these ports instead: 4001, 8080, 8081, 8500, 5672, 15672, 5432, 6379, 9090, 3000.
If Windows asks "allow Docker on private networks", answer Yes.

### Step 4: start (the leader goes first)
**Leader, platform and S1:**
```powershell
docker compose -f infra/multi-server/platform.yml --env-file infra/multi-server/.env up -d
docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env up -d --build s1-identity
```
Open http://localhost:8500 (Consul). Tell the group: "platform is up".

**Everyone else, only after "platform is up"** (replace `s2-parts` by your Docker name from section 3):
```powershell
docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env up -d --build s2-parts
```
S6 starts both containers: `... up -d --build s6-notification s6-worker`.

### Step 5: check your service
```powershell
curl.exe http://localhost:4002/health         # your port; must print {"status":"ok"} or similar
docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env ps
```
Then open `http://<leader address>:8500`: your service must be listed in green. Tell the group "S2 ok".

### Step 6: keep it running
Leave the PC on, awake, Docker open, on the same network, until the leader says "finished". Do not run updates, `git pull`,
or anything heavy (video, downloads) during the demo.

---

## 6. The leader's check and the demo

Check from any PC with Python:
```powershell
python tools/proof/multi_server_proof.py --consul http://<leader address>:8500 --gateway http://<leader address>:8080 --out proof.md --json proof.json
```
It prints each service, the machine it runs on, its health, and the number of distinct machines. Keep `proof.md` and `proof.json`: they are the evidence
(put them in `docs/wams/evidence/`). The proof page is `docs/wams/04-multi-server-proof/index.html`.

Frontend (on the leader's PC): copy `infra/frontend-gateway.env.example` to `frontend/.env.local`, then `cd frontend`, `npm install`, `npm run dev`. Open http://localhost:5173.
The nine demo steps are on slide 12 of the presentation. Everyone else stays ready to show their own service on request: its folder, its tests
(`docs/wams/02-technical-report.md`, section 8), its line in Consul and its logs:
```powershell
docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env logs --tail 50 s2-parts
```

---

## 7. Rules (mandatory)

1. You **run** the project, you do not change it. The only file you create is your own `.env` (section 5, step 2); do not edit, move or delete anything else.
2. **Only the leader pushes to GitHub.** Nobody else pushes, creates branches or opens pull requests.
3. Found a bug or something unclear? Do not fix it yourself. Send the leader the **exact error text** and the output of the logs command above. The leader changes the code, pushes, and tells you to `git pull`.
4. The leader freezes the code 48 hours before project day. After that, only the steps of this guide.
5. Never change the shared secrets. Never set `OTP_FIXED_CODE`: one-time codes are always random (printed in the S1 logs).
6. Never run `docker compose down -v` or `docker system prune`: they delete the data.
7. Never share the `.env` file outside the group.
8. Something does not work? Do not experiment on the PCs of others. Ask the leader.

---

## 8. If something goes wrong

| Symptom | Cause | Fix |
| --- | --- | --- |
| Service missing in Consul | Wrong `HOST_IP`, port closed, or different network | Check `HOST_IP` is your own address, redo the firewall step, same Wi-Fi |
| Container stops at once | Platform not up yet, or `PLATFORM_IP` wrong | Wait for "platform is up"; check `.env`; `docker compose ... logs s2-parts` |
| Error 401 on every request | Different `JWT_SECRET` or `SERVICE_KEY` | Copy the leader's `.env` again, change only `HOST_IP` |
| "port is already allocated" | Something else uses your port | Close it, or `docker compose ... stop`, then `docker compose ... start` |
| Cannot reach another PC | Wi-Fi isolates devices, or the firewall blocks | Use a phone hotspot for everyone; redo the firewall step |
| "docker daemon is not running" | Docker Desktop is closed | Start Docker Desktop, wait for "Engine running" |
| First build very slow | Downloading images | Do it at home before project day (section 2, step 5) |

To stop your service at the end (does not delete data): `docker compose -f infra/multi-server/services.yml --env-file infra/multi-server/.env stop s2-parts`.

---

## 9. Where to read more

| File                                                                                                                              | Content                                                               |
| --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| [`README.md`](README.md)                                                                                                          | How the whole project fits together, run everything on one PC         |
| [`docs/wams/README.md`](docs/wams/README.md)                                                                                      | The WAMS deliverables: descriptor, report, presentation, proof page   |
| [`infra/multi-server/README.md`](infra/multi-server/README.md)                                                                    | The multi-server files in detail                                      |
| [`docs/microservices/README.md`](docs/microservices/README.md)                                                                    | The microservices course, explained from zero                         |
| [`docs/INTEGRATION.md`](docs/INTEGRATION.md), [`contract/README.md`](contract/README.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md) | For the leader: the rules every service follows, and the Git workflow |
