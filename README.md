# NPI — Dynatrace Config Migration Tool (Python edition)

Replaces the old .NET / React build with a single FastAPI + Jinja2 + Bootstrap app.
**No build step.** Copy the folder, double-click `run.bat`, done.

```
URL on the corporate network:  https://dynaautomation.mehmail.loc/NPI
Local URL on the host:         http://127.0.0.1:7180
```

---

## Folder layout

```
C:\NPI_New\
├── config.json                 ← all settings: port, AD on/off, Dynatrace tokens
├── run.bat                     ← start (called by Task Scheduler at boot)
├── stop.bat                    ← kill anything on port 7180
├── run.py                      ← serves the FastAPI app via uvicorn (or waitress)
├── requirements.txt
│
├── app\                        ← FastAPI source (edit-and-restart, no build)
│   ├── main.py
│   ├── config.py
│   ├── session.py
│   ├── routes\ (pages.py, api.py)
│   └── services\ (auth.py, dynatrace.py, migration.py, userstore.py)
│
├── templates\                  ← Jinja2 HTML
├── static\                     ← CSS, JS, vendor (Bootstrap is already bundled)
├── data\                       ← users.json, history.jsonl  (created on first run)
├── logs\                       ← rotating app.log + run.bat stdout
├── libraries\                  ← put offline pip wheels here (see below)
└── deploy\
    ├── web.config              ← IIS reverse-proxy snippet
    ├── iis-root\               ← physical path to mount as the /NPI application
    ├── install_task.bat        ← register the Task Scheduler job
    ├── uninstall_task.bat
    └── setup_iis_app.ps1       ← provision /NPI under your existing IIS site
```

---

## First-time setup on the offline server

### 1. Copy the folder

Copy the entire `C:\NPI_New` folder onto the target server (same path).

### 2. Install Python 3.11 (one-time)

If Python is already on the host, skip this. Otherwise:

- Use the offline installer you copied in.
- Tick **"Add python.exe to PATH"** during install.

Alternative — drop a portable Python under `C:\NPI_New\python\` (the `python.exe`
directly in that folder). `run.bat` auto-detects it and prefers it over the system
Python.

### 3. Install the pip dependencies (offline)

The wheels live in `libraries\` (copy them in from your build host with
`pip download -r requirements.txt -d libraries`). Then on the server:

```powershell
cd C:\NPI_New
python -m pip install --no-index --find-links=libraries -r requirements.txt
```

If you skipped `ldap3` because AD is currently disabled, the app will still start
fine — `ldap3` is only imported when someone tries to authenticate against AD.

### 4. Edit `config.json`

Open `C:\NPI_New\config.json` and fill in:

| Section | Field | What to put |
|---|---|---|
| `port` | | Keep `7180` (or anything 7000–7999 that's free) |
| `auth.ad_enabled` | | `false` for now → no login screen, every visitor is auto-admin |
| `auth.session_secret` | | Replace the placeholder with a random 64-char string |
| `auth.local_admin_password` | | Change before deploying |
| `dynatrace.base_url` | | e.g. `https://dynatrace-managed.bank.local/e` |
| `dynatrace.environments.PROD.env_id` | | The 8-char Dynatrace Managed environment ID |
| `dynatrace.environments.PROD.api_token` | | Paste the API token for that env |
| …same for TEST and DEV | | |

After saving you can either restart the service, or hit **Reload config.json**
from the Settings page (Admin only).

### 5. Smoke-test it manually

```powershell
cd C:\NPI_New
.\run.bat
```

Open another terminal:

```powershell
Invoke-WebRequest http://127.0.0.1:7180/api/admin/health
# expect: {"status":"healthy"}
Start-Process http://127.0.0.1:7180/
```

Ctrl-C the first window when you're satisfied.

### 6. Register the boot task

```powershell
cd C:\NPI_New\deploy
.\install_task.bat                # run as Administrator
schtasks /Run /TN "NPI"            # start it immediately, without rebooting
```

Verify with `schtasks /Query /TN "NPI" /V /FO LIST`.

### 7. Wire IIS so users can reach `https://dynaautomation.mehmail.loc/NPI`

Prerequisites on the IIS box (install once):

- **URL Rewrite 2.x** — `C:\HUM\rewrite_amd64_en-US.msi`
- **Application Request Routing 3.x** — `C:\HUM\requestRouter_amd64.msi`
- After installing ARR, open IIS Manager → server root → **Application Request
  Routing Cache** → **Server Proxy Settings…** → tick **Enable proxy**.

Then provision the `/NPI` sub-application under the existing IIS site that
already serves `dynaautomation.mehmail.loc`:

```powershell
# Find the parent site name first
Get-Website | Where-Object { $_.Bindings.Collection.bindingInformation -match 'dynaautomation' }

# Then mount /NPI under it
cd C:\NPI_New\deploy
powershell -ExecutionPolicy Bypass -File .\setup_iis_app.ps1 -ParentSite "Default Web Site"
```

That script:

1. Creates an app pool **NPIPool** (NoManagedCode, AlwaysRunning).
2. Adds a new IIS application **/NPI** under the parent site, with physical path
   `C:\NPI_New\deploy\iis-root\` (which contains the `web.config` reverse-proxy
   rule).
3. Globally enables ARR proxy.

Browse to `https://dynaautomation.mehmail.loc/NPI` — you should land on the
migration page directly (no login, since AD is off).

---

## Day-to-day operations

| Action | Command |
|---|---|
| Start NPI | `schtasks /Run /TN "NPI"` |
| Stop NPI  | `schtasks /End /TN "NPI"` *or* `C:\NPI_New\stop.bat` |
| Restart NPI | `C:\NPI_New\stop.bat` then `schtasks /Run /TN "NPI"` |
| Tail logs | `Get-Content C:\NPI_New\logs\app.log -Tail 80 -Wait` |
| Reload config without restart | Settings page → **Reload config.json + users.json** (Admin only) |
| Migration history | History page (Admin only). Backed by `data\history.jsonl` |

---

## Enabling AD authentication later

In `config.json`:

```json
"auth": {
  "ad_enabled": true,
  ...
  "ad": {
    "domain": "MEHMAIL",
    "ldap_server": "10.18.72.100",
    "ldap_port": 636,
    "use_ssl": true,
    "base_dn": "DC=mehmail,DC=loc",
    ...
  }
}
```

Then either:

- Restart Task Scheduler task: `schtasks /End /TN "NPI"; schtasks /Run /TN "NPI"`, OR
- Hit **Reload config.json + users.json** in the Settings page (immediate, no
  restart).

When AD is on, users see the **/login** page. Auth flow:

1. Local admin (`local_admin_username` / `local_admin_password`) always works.
2. Otherwise the username/password is bound against AD via `ldap3`.
3. On success, the user's AD `memberOf` groups are crossed against
   `data\users.json` to resolve a role (Admin / Operator / Viewer).
4. The `super_admin_username` always gets Admin regardless of users.json.

Edit role mappings in the **Settings → Users & groups** table, or by editing
`data\users.json` and clicking **Reload config.json + users.json**.

---

## Adding / removing Dynatrace environments

Edit `config.json` → `dynatrace.environments` — add `STAGE`, `QA`, whatever:

```json
"STAGE": { "env_id": "stage-env-id", "api_token": "..." }
```

Reload config from the Settings page. The new environment shows up in the
source/target dropdowns immediately. No code changes needed.

---

## What's NOT in this rewrite (deliberately)

- No SQL Server dependency. History is stored as JSON-lines in `data\history.jsonl`.
- No JWT. Sessions are signed cookies (Starlette `SessionMiddleware`).
- No build step. Edit `.py` / `.html` / `.css` / `.js`, restart NPI.

---

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `https://...loc/NPI` shows 502.3 | NPI isn't running. `schtasks /Query /TN "NPI"` and `stop.bat` then `schtasks /Run`. |
| `https://...loc/NPI` shows 500.21 or static paths return 404 | ARR or URL Rewrite isn't installed. Install both MSIs and enable ARR proxy. |
| Preview/Execute returns `Unknown environment` | Env name in `config.json` doesn't match dropdown casing. Names are case-sensitive. |
| Preview/Execute returns `Dynatrace API error 401` | API token in `config.json` is wrong, lacks scopes, or has expired. |
| Login page never appears, but you want AD auth | Flip `auth.ad_enabled` to `true` and reload config. |
| Port 7180 is in use | Change `config.json` → `port`. Update `stop.bat` arg / `web.config` rewrite URL if needed. |
