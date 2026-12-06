# Judol Recon Harness

Read-only OSINT harness for **IMPHNEN Hackathon 303**. Give it one illegal online gambling (judol) domain and it
collects public evidence, uses DeepSeek (via Netra) to classify and summarise it, groups related domains into a
cluster, and builds the two deliverables: `claims.json` and a dossier PDF. A local web UI lets you run everything,
chat with DeepSeek about the evidence, let it browse the site read-only, and track team progress in a shared
Google Sheet.

> **Read-only by design.** The harness only sends `GET`/`HEAD` to target sites. It never submits forms, logs in,
> touches deposit flows, exploits anything, or uses a secret it finds. The full rules are in [CLAUDE.md](CLAUDE.md)
> (sections 2 and 3). Abuse reports are drafted, never sent automatically.

> **Responsible use.** This is a public, MIT-licensed tool for passive, read-only OSINT on illegal gambling sites.
> Use it only on sites you have a lawful reason to research, keep the hard limits in CLAUDE.md, and report
> findings to the proper authority (e.g. aduankonten.id). It is not an attack tool; do not modify it into one.
> The team-sheet features (section 5) need your own Google Sheet and Apps Script deployment.

---

## Contents

1. [Requirements](#1-requirements)
2. [Install (step by step)](#2-install-step-by-step)
3. [Setting up with Claude Code](#3-setting-up-with-claude-code)
4. [Daily use](#4-daily-use)
5. [Team progress sheet](#5-team-progress-sheet)
6. [Updating](#6-updating)
7. [Troubleshooting](#7-troubleshooting)
8. [Safety and privacy](#8-safety-and-privacy)
9. [License](#9-license)

---

## 1. Requirements

| What | Why |
|---|---|
| **Ubuntu 22.04+** or **Windows 10/11** | Everything runs in a Linux Docker container. On Windows, Docker Desktop is enough: no Ubuntu, no WSL distro, no `make` (use `.\run` instead, see [Windows](#windows-docker-desktop-no-ubuntu)). |
| **Docker** (Engine on Ubuntu, Docker Desktop on Windows) | Holds Python, Chromium, nuclei, whatweb: nothing else to install. |
| `git` (+ `make` on Ubuntu) | Get the code, run the commands. |
| ~6 GB free disk, 4 GB RAM | The image is about 5 GB (Chromium + tools). |
| **Netra API key** | DeepSeek access. Ask the team lead for the team key. |
| Internet access | Targets, crt.sh, Netra, the team sheet. |

A home connection is better than a cloud/datacenter VM: many judol sites block datacenter IPs.

---

## 2. Install (step by step)

The steps below are for Ubuntu. On Windows, follow [Windows](#windows-docker-desktop-no-ubuntu) instead; steps 5 to 7
are the same with `.\run` in place of `make`.

### Step 1: Get access to the repo

The repo is public: no access needed. To push changes, ask the owner to add you as a collaborator.

### Step 2: Install the basics and Docker (Ubuntu)

```bash
sudo apt update && sudo apt install -y git make curl
curl -fsSL https://get.docker.com | sudo sh          # official Docker install script
sudo usermod -aG docker "$USER"                       # use docker without sudo
newgrp docker                                         # or log out and back in
docker run --rm hello-world                           # should print "Hello from Docker!"
```

### Step 3: Clone

```bash
cd ~
git clone https://github.com/britoddd/judol-recon-harness.git judol
cd judol
```


### Step 4: Run setup

```bash
make setup
```

This checks Docker and disk space, creates `secrets.env` (readable by you only, ignored by git), creates
`output/`, and builds the image (5 to 10 minutes the first time). It is safe to run again.

### Step 5: Fill in `secrets.env` (yourself, in an editor)

```bash
nano secrets.env        # or: code secrets.env
```

| Variable | Required | Value |
|---|---|---|
| `NETRA_API_KEY` | **yes** | The team's Netra key. |
| `URLSCAN_API_KEY` | no | urlscan.io key; without it urlscan lookups are skipped. |
| `NETRA_RPM` | no | DeepSeek calls per minute for the whole machine. Default `10` (Netra allows 30). |
| `NETRA_BASE_URL` | no | Netra API address. Empty = `https://api.netraruntime.com/v1` (the committee's claims example; the handbook's `api.netra.sh` also works). Set it if your key belongs to another endpoint. |
| `AI_BASE_URL` | no | Use another OpenAI-compatible AI provider instead of Netra (see [Custom AI provider](#custom-ai-provider-or-local-ollama)). Empty = Netra. |
| `AI_MODEL` | with `AI_BASE_URL` | Model id at that provider, e.g. `qwen2.5:7b`. |
| `AI_API_KEY` | depends | Key for that provider. Not needed for Ollama. |
| `HARNESS_UA` | no | Empty = the harness identifies itself. `browser` = a normal Chrome User-Agent, only for sites that block research clients (see [Troubleshooting](#7-troubleshooting)). |
| `SHEET_URL` | no | The team sheet web app URL (ends in `/exec`). From the team lead. |
| `SHEET_TOKEN` | no | The team sheet secret. From the team lead. |
| `TEAM_MEMBER` | with the sheet | Your name, as it should appear in "Checked by". |

Never paste these values into a chat, an issue, or a commit.

### Step 6: Check everything

```bash
make doctor
```

Every line should say `ok` (a few `warn` lines are fine). It checks your keys (without printing them), the
output folder, the tools, the Netra connection and the team sheet. Fix any `FAIL` line, then run it again.

### Step 7: Start the web UI

```bash
make serve
```

Open **http://localhost:8000**.

- Ubuntu VM with a desktop: open Firefox inside the VM.
- VM without a desktop, or a remote machine: on your own PC run
  `ssh -L 8000:localhost:8000 <user>@<vm-address>`, then open http://localhost:8000 on your PC.

The UI listens on `127.0.0.1` only; it is not reachable from the network.

First time: on the home page fill the **Team** card (team name, leader email). It is used for every seed.

### Custom AI provider or local Ollama

The default is DeepSeek through Netra (the hackathon endpoint). Any OpenAI-compatible endpoint works instead: set
`AI_BASE_URL`, `AI_MODEL` and, if the provider needs one, `AI_API_KEY` in `secrets.env`. `NETRA_API_KEY` can then stay
empty. `ai_used` in claims.json and the dossier names the model and host actually called.

**Local Ollama** (nothing leaves your machine):

1. Install [Ollama](https://ollama.com/download) and pull a model: `ollama pull qwen2.5:7b` (any chat model works;
   bigger models extract payment fields better).
2. In `secrets.env`:
   ```
   AI_BASE_URL=http://host.docker.internal:11434/v1
   AI_MODEL=qwen2.5:7b
   ```
3. `make doctor` / `.\run doctor` should show `AI API: HTTP 200`.

On Windows and macOS (Docker Desktop) that is all. On Ubuntu, Ollama listens on 127.0.0.1 only, so the container
cannot reach it: run `sudo systemctl edit ollama`, add `[Service]` / `Environment="OLLAMA_HOST=0.0.0.0"`, then
`sudo systemctl restart ollama` (block port 11434 in your firewall if the machine is on a shared network).
A local model can take minutes on its first answer while it loads; the harness waits up to 10 minutes per call.

**Other providers** (OpenRouter, OpenAI, LM Studio, vLLM, …): their `/v1` base URL, model id and key. The
`NETRA_RPM` budget (default 10 calls/minute) applies to every provider.

### Windows (Docker Desktop, no Ubuntu)

1. Install [Git for Windows](https://git-scm.com/download/win) and
   [Docker Desktop](https://www.docker.com/products/docker-desktop/) (keep the default WSL 2 backend; Docker Desktop
   manages it, you do not install Ubuntu). Start Docker Desktop and wait for "Engine running".
2. In PowerShell or Command Prompt:
   ```powershell
   git clone https://github.com/britoddd/judol-recon-harness.git judol
   cd judol
   .\run setup            # checks Docker, creates secrets.env, builds the image
   notepad secrets.env    # fill NETRA_API_KEY yourself (step 5)
   .\run doctor
   .\run serve            # then open http://localhost:8000
   ```

Every `make` target has a `.\run` twin; variables become switches:

| Ubuntu | Windows |
|---|---|
| `make all DOMAIN=site.com` | `.\run all -Domain site.com` |
| `make recon DOMAIN=site.com DRY=1` | `.\run recon -Domain site.com -Dry` |
| `make cluster DOMAIN=site.com APPROVE=1` | `.\run cluster -Domain site.com -Approve` |
| `make hunt KEYWORD=gacor DAYS=3` | `.\run hunt -Keyword gacor -Days 3` |
| `make triage DOMAINS="a.com b.com"` / `SITES=f` / `SHEET=1` | `.\run triage -Domains "a.com b.com"` / `-Sites f` / `-Sheet` |

`run.cmd` starts `run.ps1` with `-ExecutionPolicy Bypass`, so no PowerShell policy change is needed. The `sudo`/`chown`
hints in `make doctor` do not apply on Windows.

---

## 3. Setting up with Claude Code

Claude Code can do most of the setup for you and explain errors. It reads [CLAUDE.md](CLAUDE.md) automatically,
which holds the harness rules (read-only, hard limits) and setup rules for the assistant.

1. Install Claude Code on the machine (see https://docs.claude.com/en/docs/claude-code/setup), then:
   ```bash
   cd ~/judol && claude
   ```
2. Paste this prompt:
   ```text
   Help me set up this harness by following README.md section 2. Run make setup and make doctor, read their
   output, and fix what fails. Do not open, print, or edit secrets.env: tell me when I need to fill it in, and
   I will do it myself in an editor. Ask before any sudo command.
   ```
3. When it asks, fill `secrets.env` yourself (step 5), then tell it "done" so it can run `make doctor`.

Good to know:

- `make doctor` output never contains secret values, so it is safe for Claude Code to read and to share.
- Claude Code follows CLAUDE.md: it refuses anything outside read-only recon (POST to a target, login, forms,
  exploits, using leaked credentials). That is intended.
- Keys stay out of the conversation: if you ever paste one by mistake, ask the team lead to rotate it.

---

## 4. Daily use

### In the web UI (recommended)

| Page | What you do there |
|---|---|
| **Seeds** (home) | Start a **New run** for a domain, see all seeds, the team sheet, and changes waiting for approval. **Auto-run all sheet domains** (switch) runs the full read-only pipeline on every team-sheet domain, one at a time, until all are done; it survives a restart and retries a domain up to 3 times (also when DeepSeek gave no answer). It claims each sheet row first (Checked by: `<you> (auto)`, so teammates skip it), writes the results there flagged `⚑ AUTO: perlu dicek ulang` for a human to re-check, and opens a DeepSeek summary chat per domain. The **Last run** column marks each run `manual`, `chat` or `auto-run`. **Rebuild all claims + dossiers** rebuilds claims.json, dossier.pdf and the dashboard of every built seed from saved evidence (no site is contacted), e.g. after the claim rules change. The **Est.** column shows each seed's indicative score from its claims.json (capped at 20), with a team total above the list (best 4 seeds in full, the rest x0.5); filter by domain or status and sort by estimate or last run. |
| **Run** | Per-domain input (category, found-at, ad URLs, ticket numbers…), **Run full pipeline**, re-run recon, rebuild claims + dossier, approve **cluster candidates**, live log, this domain's team-sheet row. |
| **Dashboard** | Overview of one run: score estimate, claims, stage status, payments, trackers, exposed paths, screenshots, request log. |
| **DeepSeek** (chat) | Ask about the evidence. DeepSeek can propose actions as cards: re-run a stage, screenshot a path, drive a **live read-only browser** on the seed, read an evidence file, update the team sheet. Nothing runs until you click **Run**, unless **Auto mode** is on. Left: outputs (Build PDF + JSON, manual edits), chats, evidence files. Right: preview. **Stats** in the top bar shows token speed and counts. |

**Auto mode** (switch next to Send): DeepSeek runs every read-only action on its own (up to 30 per question) and
keeps going if you close the tab. **Stop** ends it after the current step. Team-sheet edits are only queued for
approval, never written in auto mode.

A typical seed:

1. Open the site in your own browser first: it must be live judol.
2. Seeds → **New run** → domain → **Run full pipeline**.
3. Check the **Dashboard**. Fix gaps with the chat (DeepSeek proposes captures and browser steps).
4. **Run** page → approve cluster candidates if any → **Rebuild claims + dossier**.
5. Take real-browser screenshots with the URL bar and clock visible, put them in `output/<domain>/manual/`
   (the headless browser has no URL bar; the handbook wants one).
6. Submit `output/<domain>/claims.json` and `output/<domain>/dossier.pdf`.

### On the command line

| Command | Does |
|---|---|
| `make all DOMAIN=site.com` | Full read-only pipeline: recon, cluster discovery, claims, dossier. |
| `make recon DOMAIN=site.com` | Recon stages only. |
| `make cluster DOMAIN=site.com APPROVE=1` | Fetch and validate cluster candidates (read-only). |
| `make dossier DOMAIN=site.com` | Rebuild `claims.json` + PDF from the evidence. |
| `make report-draft DOMAIN=site.com` | Draft abuse reports (never sent). |
| `make recon DOMAIN=site.com DRY=1` | Print planned requests, send nothing. |
| `make ask DOMAIN=site.com` | Terminal chat with DeepSeek. |
| `make hunt KEYWORD=gacor DAYS=3` | Look for new candidate domains in certificate logs. |
| `make triage DOMAINS="a.com b.com"` (or `SITES=sites.txt`) | Quick score triage: cheap read-only stages only (~15-20 GET/HEAD per site, no crt.sh, nuclei, browser or DeepSeek). Prints claims already proven (now), likely extra items from a full run (potential), and dig / maybe / skip. Estimate only. |
| `make triage SHEET=1` | The same quick triage for every team-sheet row still to check (Status empty or "To check", Checked by empty or yours, not triaged yet). Each row is locked first with a `⚑ TRIAGE scanning by <you>` segment in Notes, written only if Notes did not change meanwhile, so teammates' scanners never take the same row. Afterwards the lock becomes the result (`⚑ TRIAGE <date> by <you>: now X, potensi Y/20 -> dig`). A failed scan removes its lock; a lock older than 20 min counts as abandoned. Other Notes text is kept. |
| `make doctor` / `make test` | Setup check / unit tests. |

Each domain gets its own folder, `output/<domain>/`: stage JSON files, `raw/`, `screenshots/`, `chats/`,
`requests.log` (every request: method, URL, status), `claims.json`, `dossier.pdf`, `reports/`. Running a domain
again refreshes its evidence and keeps its chats and edits. `make build` is only needed after an update.

---

## 5. Team progress sheet

The team tracks which domains are researched in one Google Sheet (tab **Judol**). The harness reads it live and
can update the team columns (Status, Checked by, Banks / e-wallets, Notes, Same operator as…). Every write is
shown as **old → new** and needs a click on **Approve & write**; a cell a teammate changed in the meantime is
never overwritten.

**Team lead, once:** in the sheet, Extensions → Apps Script → replace `Code.gs` with [`tools/Code.gs`](tools/Code.gs),
put the real secret in `SECRET`, then Deploy → Manage deployments → Edit → New version → Deploy. Share the `/exec`
URL and the secret with the team privately. Details are at the top of `tools/Code.gs`.

**Everyone:** set `SHEET_URL`, `SHEET_TOKEN`, `TEAM_MEMBER` in `secrets.env`, restart `make serve`.
On the home page, filter **To check, nobody on it** to pick a domain, **Open run**, then **Claim** on the Run page.

**Submitted:** after you send a site to the committee, click **Mark as submitted** (Seeds list, Run page, or the
DeepSeek page's Output panel). The flag is kept in `output/<seed>/submitted.json` and shows on the dashboard; Rebuild
all and auto-run then leave that seed's files alone. It also queues **Submitted at (WIB)** for the sheet, which you
approve like any other change. That column needs the current `tools/Code.gs`: the team lead deploys a new version once,
and the script adds the column header itself on the first write.

---

## 6. Updating

```bash
cd ~/judol
git pull
make build        # after every pull
make serve
```

Your `secrets.env` and `output/` are never touched by `git pull`.

---

## 7. Troubleshooting

Run `make doctor` first: it names most problems.

| Symptom | Fix |
|---|---|
| `make: command not found` | `sudo apt install -y make`. On Windows use `.\run` instead of `make`. |
| Windows: `docker` errors on `.\run` | Start Docker Desktop and wait for "Engine running". |
| `permission denied ... docker.sock` | `sudo usermod -aG docker $USER`, then log out and in (or `newgrp docker`). |
| `PermissionError` writing `output/` | The container writes as uid 1000: `sudo chown -R 1000:1000 output`. |
| `port is already allocated` on `make serve` | Another `make serve` is running: stop it (Ctrl+C) or `docker ps` then `docker stop <id>`. |
| Site answers **HTTP 429** from the first request | The site blocks identified research clients. Check: `curl -s -o /dev/null -w "%{http_code}\n" -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36" https://SITE/`. If that gives 200, set `HARNESS_UA=browser` in `secrets.env` (the dossier states it). |
| 429 after several runs | Rate limited: wait 10-15 min, set `HARNESS_DELAY=5` in `secrets.env`, run again. |
| Chat says it waits for a slot | The DeepSeek budget (`NETRA_RPM`) is shared by every run and chat on this machine. It waits, then continues. |
| Netra `HTTP 401/403` in doctor | Wrong or expired key in `secrets.env`. |
| Team sheet "did not return rows" | The team lead has not deployed the new `tools/Code.gs` version yet. |
| Team sheet "conflict" | A teammate changed that cell. Reject the proposal and make a new one. |
| `docker build` fails | Read the last lines it prints (also in `/tmp/judol-build.log`); usually network or disk space. |

---

## 8. Safety and privacy

- Only `GET`/`HEAD` to targets; only the seed domain and validated cluster domains. See [CLAUDE.md](CLAUDE.md).
- Never commit `secrets.env`, `output/`, spreadsheets or PDFs (they are in `.gitignore`). Check `git status` before
  every commit.
- Player personal data (NIK, phone numbers, leaked logins) is redacted before it reaches DeepSeek or the dossier.
- Exposed secrets found on a target stay in the local `output/` folder and are never used.
- The dossier becomes a public document after submission.
- The code is public; your evidence is not. Never commit `output/`, dossiers, claims files or domain lists
  (`output/` and `docs/` are in `.gitignore`).

---

## 9. License

[MIT](LICENSE). Use is subject to the responsible-use note at the top and the hard limits in [CLAUDE.md](CLAUDE.md).
