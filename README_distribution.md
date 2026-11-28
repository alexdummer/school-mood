# SchoolMood – Offline-Testversion verteilen (Windows / DSGVO-konform)

Dieses Setup ermöglicht die Verteilung von **SchoolMood** als **100 % lokale Windows-Testversion** ohne Internetverbindung und ohne Weitergabe des Python-Quellcodes von `src/`.

## 1. Vor dem Build konfigurieren

Öffne `src/license.py` und passe folgende drei Werte an:

1. `DEFAULT_TRIAL_EXPIRES_AT = date(2026, 12, 31)` – festes Ablaufdatum für den Test-Build.
2. `_LICENSE_SECRET = b"..."` – eigenen, langen Zufalls-String eintragen (vor dem ersten echten Build unbedingt ändern!).
3. `CONTACT_INFO = "..."` – deine E-Mail-Adresse / Webseite für den Sperrbildschirm.

> **Wichtig:** Wenn du `_LICENSE_SECRET` änderst, können nur Lizenzschlüssel aktiviert werden, die mit genau diesem Secret erzeugt wurden.

## 2. Windows-Bundle (.exe + kompilierte `.pyd`-Module) erstellen

Auf einem Windows-Rechner im Projektordner:

```powershell
pip install -r requirements.txt
pip install nuitka
python scripts/build_windows.py
```

Das fertige Bundle liegt anschließend unter `dist\SchoolMood\`:
- `SchoolMood.exe` startet die App lokal auf `127.0.0.1:8501` und öffnet den Browser.
- Alle Module aus `src/` (inkl. `license.py`) liegen als kompilierte Windows-Binaries (`.pyd`) vor – kein Klartext-Quellcode.
- `scripts/generate_license.py`, `app_cloud.py` und lokale `.db`-Dateien werden **nicht** mitverpackt.
- Stremlit-Telemetrie (`gatherUsageStats`) ist vollständig deaktiviert.

Diesen Ordner `dist\SchoolMood\` kannst du als `.zip` an Testschulen weitergeben.

## 3. Offline-Schutzfunktionen

- **Ablaufdatum:** Nach Überschreiten von `DEFAULT_TRIAL_EXPIRES_AT` sperrt die App automatisch mit dem Sperrbildschirm und verhindert den Zugriff auf Kiosk und Dashboard.
- **Anti-Clock-Rollback:** Die App speichert den zuletzt gesehenen Zeitstempel HMAC-signiert in `.schoolmood_state.dat` und gleicht ihn mit den Zeitstempeln der lokalen SQLite-Datenbanken ab. Wird die Systemuhr zurückgestellt oder die Statusdatei manipuliert, wird die Testversion gesperrt.
- **Kein Datenversand:** Alle Prüfungen laufen zu 100 % offline.

## 4. Testzeitraum verlängern oder Vollversion freischalten (Offline-Lizenzschlüssel)

Mit dem Admin-Skript `scripts/generate_license.py` (bleibt ausschließlich bei dir!) erzeugst du signierte Schlüssel, die Tester direkt in der App (Sidebar oder Sperrbildschirm) eingeben können:

```powershell
# Testzeitraum verlängern (z. B. bis 31.03.2027):
python scripts/generate_license.py --school "Grundschule Muster" --expires 2027-03-31 --type trial

# Unbefristete Vollversion freischalten:
python scripts/generate_license.py --school "Grundschule Muster" --perpetual
```

Der erzeugte Schlüssel (`SM1-...`) wird von der App lokal in `license.key` gespeichert und sofort offline verifiziert.
