"""
Offline-Lizenz- und Testzeitraum-Modul für die lokale SchoolMood-Version (app.py).

Funktioniert zu 100 % offline (keine Netzwerkverbindungen, DSGVO-konform):
- Festes Standard-Ablaufdatum für Test-Builds (DEFAULT_TRIAL_EXPIRES_AT)
- Signierte Offline-Lizenzschlüssel (HMAC-SHA256) zum Verlängern oder Freischalten
- Offline-Zeitschutz gegen Zurückstellen der Systemuhr
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timezone
import glob
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import streamlit as st

# ---------------------------------------------------------------------------
# Build-Konfiguration (vor dem Paketieren für Tester anpassen!)
# ---------------------------------------------------------------------------

# Standard-Ablaufdatum für Testversionen ohne Lizenzschlüssel (JJJJ, M, T)
DEFAULT_TRIAL_EXPIRES_AT = date(2026, 12, 31)

# Geheimer Signaturschlüssel (vor der ersten echten Verteilung unbedingt ändern
# und denselben Wert in scripts/generate_license.py verwenden!)
_LICENSE_SECRET = b"CHANGE-ME-BEFORE-RELEASE-SCHOOLMOOD-2026"

# Kontaktinfo auf dem Sperrbildschirm
CONTACT_INFO = "Bitte kontaktiere den Anbieter für eine Verlängerung oder Vollversion."

# Toleranz für Systemzeit-Schwankungen / Zeitumstellung (in Sekunden)
_CLOCK_ROLLBACK_TOLERANCE_SECONDS = 3600

_LICENSE_FILE = Path("license.key")
_STATE_FILE = Path(".schoolmood_state.dat")
_KEY_PREFIX = "SM1"


# ---------------------------------------------------------------------------
# Signatur & Schlüssel-Verarbeitung
# ---------------------------------------------------------------------------


def _sign(data: bytes) -> str:
    return hmac.new(_LICENSE_SECRET, data, hashlib.sha256).hexdigest()[:16]


def create_license_key(
    school: str = "*",
    expires: str = "PERPETUAL",
    license_type: str = "full",
) -> str:
    """Erzeugt einen signierten Offline-Lizenzschlüssel."""
    payload = {
        "school": school.strip() or "*",
        "expires": expires,
        "type": license_type,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign(encoded.encode("ascii"))
    return f"{_KEY_PREFIX}-{encoded}-{sig}"


def verify_license_key(key: str) -> tuple[bool, dict | str]:
    """Prüft einen Offline-Lizenzschlüssel. Gibt (ok, payload_oder_fehler) zurück."""
    cleaned = key.strip()
    parts = cleaned.split("-")
    if len(parts) != 3 or parts[0] != _KEY_PREFIX:
        return False, "Ungültiges Schlüsselformat."

    _, encoded, provided_sig = parts
    expected_sig = _sign(encoded.encode("ascii"))
    if not hmac.compare_digest(provided_sig, expected_sig):
        return False, "Ungültige Lizenz-Signatur."

    try:
        padding = "=" * (-len(encoded) % 4)
        raw = base64.urlsafe_b64decode(encoded + padding)
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return False, "Lizenzdaten konnten nicht gelesen werden."

    expires = payload.get("expires")
    if expires != "PERPETUAL":
        try:
            date.fromisoformat(expires)
        except Exception:
            return False, "Ungültiges Ablaufdatum im Lizenzschlüssel."

    return True, payload


def _load_saved_license() -> dict | None:
    """Liest und verifiziert eine lokal gespeicherte license.key-Datei."""
    if not _LICENSE_FILE.exists():
        return None
    try:
        key_text = _LICENSE_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    ok, result = verify_license_key(key_text)
    if ok and isinstance(result, dict):
        return result
    return None


def _save_license_key(key: str) -> tuple[bool, str]:
    """Validiert und speichert einen neuen Lizenzschlüssel lokal."""
    ok, result = verify_license_key(key)
    if not ok:
        return False, str(result)
    try:
        _LICENSE_FILE.write_text(key.strip() + "\n", encoding="utf-8")
    except OSError as exc:
        return False, f"Lizenzdatei konnte nicht gespeichert werden: {exc}"
    return True, "Lizenzschlüssel erfolgreich aktiviert!"


# ---------------------------------------------------------------------------
# Offline-Zeitschutz (Anti-Clock-Rollback)
# ---------------------------------------------------------------------------


def _get_max_db_timestamp() -> float:
    """Liest den jüngsten bekannten Zeitstempel aus lokalen SQLite-Datenbanken."""
    max_ts = 0.0
    for db_path in glob.glob("stimmung_*.db"):
        try:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            for query in (
                "SELECT MAX(voted_at) FROM votes",
                "SELECT MAX(started_at) FROM sessions",
            ):
                try:
                    row = cur.execute(query).fetchone()
                    if row and row[0]:
                        dt = datetime.fromisoformat(str(row[0]))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        max_ts = max(max_ts, dt.timestamp())
                except Exception:
                    continue
            conn.close()
        except Exception:
            continue
    return max_ts


def _check_and_update_clock_state() -> tuple[bool, str | None]:
    """Prüft offline, ob die Systemuhr zurückgestellt oder die Statusdatei manipuliert wurde."""
    now_ts = datetime.now(timezone.utc).timestamp()
    last_seen_ts = 0.0

    if _STATE_FILE.exists():
        try:
            raw_text = _STATE_FILE.read_text(encoding="utf-8").strip()
            parts = raw_text.split("|")
            if len(parts) != 2:
                return False, "Lokale Statusdatei ist beschädigt oder wurde manipuliert."
            ts_str, sig = parts
            if not hmac.compare_digest(sig, _sign(ts_str.encode("ascii"))):
                return False, "Lokale Statusdatei wurde manipuliert."
            last_seen_ts = float(ts_str)
        except Exception:
            return False, "Lokale Statusdatei konnte nicht verifiziert werden."

    db_max_ts = _get_max_db_timestamp()
    reference_ts = max(last_seen_ts, db_max_ts)

    if reference_ts > 0 and now_ts + _CLOCK_ROLLBACK_TOLERANCE_SECONDS < reference_ts:
        return (
            False,
            "Die Systemzeit liegt deutlich vor der zuletzt protokollierten Nutzung. "
            "Bitte korrigiere die Systemuhr deines Computers.",
        )

    new_ts = max(now_ts, last_seen_ts)
    ts_payload = f"{new_ts:.0f}"
    signed_state = f"{ts_payload}|{_sign(ts_payload.encode('ascii'))}"
    try:
        _STATE_FILE.write_text(signed_state, encoding="utf-8")
    except OSError:
        pass
    return True, None


# ---------------------------------------------------------------------------
# Lizenzstatus & Streamlit-UI
# ---------------------------------------------------------------------------


def get_license_status() -> dict:
    """Ermittelt den aktuellen Offline-Lizenz- bzw. Teststatus."""
    saved = _load_saved_license()
    today = date.today()

    if saved is not None:
        expires_str = saved.get("expires", "PERPETUAL")
        lic_type = saved.get("type", "full")
        school = saved.get("school", "*")

        if expires_str == "PERPETUAL":
            return {
                "valid": True,
                "is_trial": False,
                "expires_at": None,
                "days_left": None,
                "school": school,
                "reason": None,
            }

        expires_at = date.fromisoformat(expires_str)
        clock_ok, clock_err = _check_and_update_clock_state()
        if not clock_ok:
            return {
                "valid": False,
                "is_trial": lic_type == "trial",
                "expires_at": expires_at,
                "days_left": 0,
                "school": school,
                "reason": clock_err,
            }

        days_left = (expires_at - today).days
        if today > expires_at:
            return {
                "valid": False,
                "is_trial": lic_type == "trial",
                "expires_at": expires_at,
                "days_left": 0,
                "school": school,
                "reason": f"Die Lizenz ist am {expires_at.strftime('%d.%m.%Y')} abgelaufen.",
            }

        return {
            "valid": True,
            "is_trial": lic_type == "trial",
            "expires_at": expires_at,
            "days_left": days_left,
            "school": school,
            "reason": None,
        }

    # Standard-Testversion (ohne license.key)
    clock_ok, clock_err = _check_and_update_clock_state()
    if not clock_ok:
        return {
            "valid": False,
            "is_trial": True,
            "expires_at": DEFAULT_TRIAL_EXPIRES_AT,
            "days_left": 0,
            "school": "*",
            "reason": clock_err,
        }

    days_left = (DEFAULT_TRIAL_EXPIRES_AT - today).days
    if today > DEFAULT_TRIAL_EXPIRES_AT:
        return {
            "valid": False,
            "is_trial": True,
            "expires_at": DEFAULT_TRIAL_EXPIRES_AT,
            "days_left": 0,
            "school": "*",
            "reason": f"Der Testzeitraum ist am {DEFAULT_TRIAL_EXPIRES_AT.strftime('%d.%m.%Y')} abgelaufen.",
        }

    return {
        "valid": True,
        "is_trial": True,
        "expires_at": DEFAULT_TRIAL_EXPIRES_AT,
        "days_left": days_left,
        "school": "*",
        "reason": None,
    }


def enforce_license() -> dict:
    """Prüft die Lizenz beim App-Start und sperrt die App bei Ablauf oder Manipulation."""
    status = get_license_status()
    if status["valid"]:
        return status

    st.title("🔒 SchoolMood – Testversion abgelaufen")
    st.error(status["reason"] or "Diese Testversion ist nicht mehr gültig.")
    st.info(CONTACT_INFO)

    st.markdown("---")
    st.subheader("🔑 Offline-Lizenzschlüssel eingeben")
    with st.form("license_unlock_form"):
        key_input = st.text_input(
            "Lizenzschlüssel",
            placeholder="SM1-...",
        )
        submitted = st.form_submit_button("✅ Lizenz aktivieren", type="primary", width="stretch")
        if submitted:
            ok, msg = _save_license_key(key_input)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    st.stop()
    return status


def show_license_sidebar_status(status: dict):
    """Zeigt den Lizenz-/Teststatus in der Sidebar und erlaubt Offline-Aktivierung."""
    st.sidebar.markdown("---")
    if not status["is_trial"] and status["expires_at"] is None:
        school = status.get("school", "*")
        label = f"✅ Vollversion ({school})" if school != "*" else "✅ Vollversion aktiv"
        st.sidebar.success(label)
        return

    expires_at = status["expires_at"]
    days_left = status["days_left"]
    exp_str = expires_at.strftime("%d.%m.%Y") if expires_at else "—"
    prefix = "🧪 Testversion" if status["is_trial"] else "📄 Zeitlizenz"

    if days_left is not None and days_left <= 7:
        st.sidebar.warning(f"{prefix}: noch **{days_left} Tag(e)** (bis {exp_str})")
    else:
        st.sidebar.info(f"{prefix}: gültig bis **{exp_str}** ({days_left} Tage)")

    with st.sidebar.expander("🔑 Lizenzschlüssel eingeben"):
        with st.form("sidebar_license_form"):
            key_input = st.text_input(
                "Lizenzschlüssel",
                placeholder="SM1-...",
                label_visibility="collapsed",
            )
            submitted = st.form_submit_button("Aktivieren", width="stretch")
            if submitted:
                ok, msg = _save_license_key(key_input)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
