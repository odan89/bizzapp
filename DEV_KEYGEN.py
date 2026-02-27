"""
DEV_KEYGEN.py — Developer-only license key generator
KEEP THIS FILE PRIVATE. Never send it to customers.

Usage:
  python DEV_KEYGEN.py                 — interactive mode
  python DEV_KEYGEN.py <MACHINE_ID>   — generate key directly
"""

import hashlib, sys

# MUST MATCH license.py exactly
DEV_SECRET = "cfed5c46f0e89be07b4dee07077a112ca3df95362aa8525437f9d3f8bcc7a3d3"

def generate_key(machine_id: str) -> str:
    raw = f"{machine_id.upper().strip()}:{DEV_SECRET}"
    h   = hashlib.sha256(raw.encode()).hexdigest().upper()[:16]
    return f"{h[0:4]}-{h[4:8]}-{h[8:12]}-{h[12:16]}"

if __name__ == "__main__":
    print("=" * 50)
    print("  مدير الأعمال - License Key Generator")
    print("=" * 50)
    mid = sys.argv[1].strip() if len(sys.argv) >= 2 else input("\n  Enter Machine ID: ").strip()
    if not mid:
        print("  Error: empty machine ID"); sys.exit(1)
    key = generate_key(mid)
    print(f"\n  Machine ID  : {mid}")
    print(f"  License Key : {key}")
    print(f"\n  Send this key to your customer ↑")
    print("=" * 50)
    input("\n  Press Enter to exit...")
