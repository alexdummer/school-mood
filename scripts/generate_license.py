#!/usr/bin/env python3
"""
Admin-Tool zum Erzeugen von Offline-Lizenzschlüsseln für SchoolMood.

WICHTIG: Dieses Skript darf NIEMALS an Tester oder Kunden weitergegeben werden!

Beispiele:
    python scripts/generate_license.py --school "Musterschule" --expires 2027-03-31 --type trial
    python scripts/generate_license.py --school "Musterschule" --perpetual
"""

from __future__ import annotations

import argparse
import base64
from datetime import date
import hashlib
import hmac
import json
from pathlib import Path
import re
import sys

KEY_PREFIX = "SM1"


def _read_secret_from_license_module() -> bytes:
    license_file = Path(__file__).resolve().parent.parent / "src" / "license.py"
    text = license_file.read_text(encoding="utf-8")
    match = re.search(r'_LICENSE_SECRET\s*=\s*b"([^"]+)"', text)
    if not match:
        raise RuntimeError("Konnte _LICENSE_SECRET in src/license.py nicht finden.")
    return match.group(1).encode("utf-8")


def generate_key(secret: bytes, school: str, expires: str, license_type: str) -> str:
    payload = {
        "school": school.strip() or "*",
        "expires": expires,
        "type": license_type,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret, encoded.encode("ascii"), hashlib.sha256).hexdigest()[:16]
    return f"{KEY_PREFIX}-{encoded}-{sig}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline-Lizenzschlüssel für SchoolMood erzeugen")
    parser.add_argument("--school", default="*", help="Schulname (Standard: * für beliebige Schule)")
    parser.add_argument("--expires", help="Ablaufdatum im Format YYYY-MM-DD (z. B. 2027-03-31)")
    parser.add_argument("--perpetual", action="store_true", help="Unbefristete Vollversion erzeugen")
    parser.add_argument(
        "--type",
        choices=["trial", "full"],
        default=None,
        help="Lizenztyp (Standard: 'full' bei --perpetual, sonst 'trial')",
    )
    args = parser.parse_args()

    if not args.perpetual and not args.expires:
        parser.error("Bitte entweder --expires YYYY-MM-DD oder --perpetual angeben.")

    if args.perpetual:
        expires = "PERPETUAL"
        license_type = args.type or "full"
    else:
        try:
            date.fromisoformat(args.expires)
        except ValueError:
            parser.error(f"Ungültiges Datum '{args.expires}'. Erwartet: YYYY-MM-DD.")
        expires = args.expires
        license_type = args.type or "trial"

    secret = _read_secret_from_license_module()
    if b"CHANGE-ME" in secret:
        print(
            "WARNUNG: _LICENSE_SECRET in src/license.py steht noch auf dem Standardwert! "
            "Bitte vor der echten Verteilung ändern.",
            file=sys.stderr,
        )

    key = generate_key(secret=secret, school=args.school, expires=expires, license_type=license_type)
    print(f"Schule:  {args.school}")
    print(f"Typ:     {license_type}")
    print(f"Gültig:  {expires}")
    print(f"Key:     {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
