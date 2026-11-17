# How to Run the Frontend Preview

**Project:** SWE30003 – Your Order We Deliver (Delivery Management System)

> **Real application:** Use `python app.py` for the working system with saved records; see section 11 and `README.md`.
> `tools/preview_frontend.py` is a **preview-only** server. It displays the eight frontend pages so they can be viewed and tested. It does **not** save any data.

---

## 1. Requirements

- **Python 3.8 or newer**: download it from https://www.python.org/downloads/
  - On Windows, **tick "Add Python to PATH"** during installation.
- A web browser (Chrome, Edge or Firefox)

Check that Python is installed:

```
python --version
```

---

## 2. Folder layout after unzipping

When you extract `SWE30003_Delivery_project_FINAL.zip`, you get **two folders, one inside the other**:

```
SWE30003_Delivery_project_FINAL\            ← outer folder (keep .venv here)
└── SWE30003_Delivery_project-main\         ← the actual project
    ├── templates\
    ├── static\
    ├── docs\
    ├── tools\
    │   └── preview_frontend.py
    └── app.py …
```

The preview command must be run from **inside `SWE30003_Delivery_project-main`**.

---

## 3. First-time setup (Windows)

1. Open the **outer** folder `SWE30003_Delivery_project_FINAL` in File Explorer.
2. Click the address bar, type `cmd` and press **Enter** to open Command Prompt there.
3. Create a virtual environment and install Flask:

```
python -m venv .venv
.venv\Scripts\activate
pip install flask
```

`(.venv)` should now appear at the start of the command line.

---

## 4. Start the preview

```
cd SWE30003_Delivery_project-main
python tools/preview_frontend.py
```

The terminal will show:

```
Serving templates from ...\SWE30003_Delivery_project-main
Open http://127.0.0.1:5000/  (add ?sample=1 for sample data)
```

Open **http://127.0.0.1:5000** in your browser.

To **stop** the server, press **Ctrl + C** in the terminal.

---

## 5. Running it again later

You don't need to install Flask again. Open Command Prompt in the outer folder and run:

```
.venv\Scripts\activate
cd SWE30003_Delivery_project-main
python tools/preview_frontend.py
```

---

## 6. Pages to check

Add `?sample=1` to any address to show the page with labelled **sample data**. Without it, the page shows its empty state.

| # | Page | Empty state | With sample data |
|---|------|-------------|------------------|
| 1 | Dashboard | http://127.0.0.1:5000/ | http://127.0.0.1:5000/?sample=1 |
| 2 | New delivery request | http://127.0.0.1:5000/requests/new | — |
| 3 | Delivery requests | http://127.0.0.1:5000/requests | http://127.0.0.1:5000/requests?sample=1 |
| 4 | Quotations | http://127.0.0.1:5000/quotes | http://127.0.0.1:5000/quotes?sample=1 |
| 5 | Staff allocation | http://127.0.0.1:5000/allocation | http://127.0.0.1:5000/allocation?sample=1 |
| 6 | Fulfilment | http://127.0.0.1:5000/fulfilment | http://127.0.0.1:5000/fulfilment?sample=1 |
| 7 | Staff management | http://127.0.0.1:5000/staff | http://127.0.0.1:5000/staff?sample=1 |
| 8 | Statistics | http://127.0.0.1:5000/statistics | http://127.0.0.1:5000/statistics?sample=1 |

Extra view: staff edit form, http://127.0.0.1:5000/staff?sample=1&edit=1

---

## 7. Quick test checklist

- [ ] Every sidebar link opens the correct page, with the active item highlighted
- [ ] **New request:** clicking **Submit request** with empty fields shows validation messages
- [ ] **New request:** entering an invalid email (e.g. `test@`) or postcode (e.g. `31`) is rejected
- [ ] **New request:** earliest time 09:00 with latest time 08:00 shows an error at the top ("There is a problem") and under the field
- [ ] **New request:** a valid form shows *"Preview only: the form was received, but nothing was saved…"*, and your entered values stay in the form
- [ ] **Staff:** submitting **Add staff member** returns you to the Staff page with the preview message
- [ ] **Unknown page:** http://127.0.0.1:5000/requests/999 shows the styled "Page not found" page
- [ ] **Requests (sample):** clicking **Cancel** opens a confirmation step before anything is submitted
- [ ] **Statistics (sample):** the Day / Week / Month / Year / Year to date selector can be clicked
- [ ] **Responsive:** narrow the browser window and check that the navigation becomes tiles at mobile width
- [ ] **Theme switch:** use the sun / monitor / moon buttons in the top bar (see section 7a)
- [ ] **Keyboard:** press **Tab**; the first item is "Skip to main content" and focus outlines are visible

---

## 7a. Light and dark mode

Use the **theme switch** in the top bar, next to **New request**:

| Button | Mode |
|--------|------|
| ☀ Sun | Light, always |
| 🖥 Monitor | System: follows your Windows / Mac setting (default) |
| ☾ Moon | Dark, always |

Your choice is saved in a browser cookie, so it stays the same on every page and after a restart.

> The switch uses a small server route (`/theme`), so it needs the preview server or the real app to be running.

---

## 8. Troubleshooting

| Problem | Fix |
|---------|-----|
| `can't open file ...\tools\preview_frontend.py` | You are in the outer folder. Run `cd SWE30003_Delivery_project-main` first. |
| `python is not recognized` | Reinstall Python with **"Add Python to PATH"** ticked, or use `py` instead of `python`. |
| `Activate.ps1 cannot be loaded` (PowerShell) | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use Command Prompt (`cmd`) instead. |
| `No module named flask` | The virtual environment is not active. Run `.venv\Scripts\activate` (from the outer folder), then `pip install flask`. |
| `Address already in use` | Run `python tools/preview_frontend.py --port 5050` and open http://127.0.0.1:5050 |
| `Could not find templates/base.html` | Run the command from inside `SWE30003_Delivery_project-main`, or use `--project "path\to\SWE30003_Delivery_project-main"` |
| Page looks unstyled | Hard-refresh the browser with **Ctrl + F5**. |
| Theme buttons do nothing | Make sure you opened the page through `http://127.0.0.1:5000` (the preview server), not by double-clicking an HTML file. |

---

## 9. Mac / Linux

Use `python3` instead of `python`, and activate the environment with `source`:

```
python3 -m venv .venv
source .venv/bin/activate
pip install flask
cd SWE30003_Delivery_project-main
python3 tools/preview_frontend.py
```

---

## 10. Before uploading to GitHub

- **Do not upload the `.venv` folder.** It is your local copy of Flask and is large.
- Upload the **contents** of `SWE30003_Delivery_project-main`.
- If teammates have already pushed backend code, upload only `templates/`, `static/`, `docs/` and `tools/` so their Python files are not overwritten.

---

## 11. Running the real application

Use Python 3.11 or newer, activate your virtual environment, stop the preview
server, and run:

```
pip install -r requirements.txt
python app.py
```

or

```
flask --app app run
```

Open http://127.0.0.1:5000/login and use the fictional local-demo account
`office@example.test` with password `DeliveryDemo123!`. To replace it with a hashed
password, run `flask --app app set-account-password --email office@example.test`.
Records submitted to this app are saved in
`data/`; the preview server described above still does not save records. See
`README.md` for the workflow, service-area configuration, tests, account setup
and role permissions.
