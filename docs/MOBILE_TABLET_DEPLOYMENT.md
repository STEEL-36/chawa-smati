# Mobile & Tablet Deployment — BizTrack

Industry-standard delivery for phones and tablets uses three tiers:

| Tier | Best for | How |
|------|----------|-----|
| **1. Responsive web (PWA-ready)** | Fastest rollout, iOS + Android browsers | Run server on HTTPS; users open URL or Add to Home Screen |
| **2. Installable PWA** | Tablet kiosks, field staff without app stores | `flet build web` + static hosting |
| **3. Native Android** | Play Store, offline shell, device APIs | `flet build aab` |

BizTrack uses a **dynamic web server** (`python main.py`) because the app needs server-side Python (SQLAlchemy, bcrypt, ReportLab). That is the same model used by most business SaaS products on mobile.

---

## 1) Responsive web on your network (development / LAN)

From the project root:

```powershell
.\scripts\run_mobile_network.ps1
```

Or:

```powershell
$env:PORT = "8080"
python -u main.py
```

Open on a phone/tablet (same Wi‑Fi):

```text
http://<your-pc-ipv4>:8080/
```

Find your IPv4 address: `ipconfig`

### Windows Firewall

If other devices cannot connect, run in **Administrator** PowerShell:

```powershell
netsh advfirewall firewall add rule name="BizTrack 8080" dir=in action=allow protocol=TCP localport=8080
```

---

## 2) Production mobile web (recommended)

### Requirements

- HTTPS domain (e.g. `https://app.yourcompany.com`)
- PostgreSQL (`DATABASE_URL`)
- Nginx reverse proxy to `127.0.0.1:8080`

### Environment

```bash
BIZTRACK_ENV=production
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/biztrack?sslmode=require
ZENITH_QR_BASE_URL=https://app.yourcompany.com
```

### Install on phone/tablet (Add to Home Screen)

**Android (Chrome):** Menu → *Install app* or *Add to Home screen*

**iPhone/iPad (Safari):** Share → *Add to Home Screen*

The UI adapts automatically:

- **Phone (≤599px):** profile app bar, **bottom navigation** (Home · Sales · Inventory · More), sticky **Record Sale / Add Expense** quick actions, slide-out drawer for all modules
- **Tablet (600–1023px):** compact navigation rail
- **Desktop (≥1024px):** full sidebar

---

## 3) Installable PWA bundle (static)

For a store-like install experience without Python on the server edge, build a PWA shell. **Note:** heavy server features still need a backend API; for BizTrack the primary path remains the dynamic server above.

```powershell
pip install "flet==0.84.0"
.\scripts\build_mobile.ps1 web
```

Output: `build/web/` — deploy behind HTTPS (Nginx `root` or CDN).

Generate icons first (auto-run by build script):

```powershell
python scripts\generate_pwa_icon.py
```

Icon file: `assets/icon.png` (512×512).

---

## 4) Native Android (Google Play)

Prerequisites: Flutter SDK (auto-installed by Flet on first build), Android SDK, signing keystore.

```powershell
.\scripts\build_mobile.ps1 aab
```

Output: `build/aab/` — upload to Google Play Console.

For sideload testing:

```powershell
.\scripts\build_mobile.ps1 apk
```

Configure signing in `pyproject.toml` per [Flet publish docs](https://flet.dev/docs/publish/).

---

## Layout breakpoints

Defined in `ui/responsive.py` (aligned with Material Design):

| Tier | Width | Navigation |
|------|-------|------------|
| Phone | ≤599px | App bar + drawer |
| Tablet | 600–1023px | Navigation rail |
| Desktop | ≥1024px | 220px sidebar |

The shell reflows automatically on window resize / device rotation.

---

## Testing checklist

- [ ] Login / register on phone portrait
- [ ] Open menu drawer and switch modules
- [ ] Tablet landscape: rail visible, content readable
- [ ] Restaurant QR order page on guest phone
- [ ] File upload/download on mobile browser
- [ ] Add to Home Screen on Android and iOS
- [ ] HTTPS certificate valid (required for PWA install on iOS)

---

## Related files

- `ui/responsive.py` — breakpoints and padding
- `main.py` — adaptive app shell
- `scripts/run_mobile_network.ps1` — LAN dev server
- `scripts/build_mobile.ps1` — PWA / APK / AAB builds
- `pyproject.toml` — Flet PWA and Android config
