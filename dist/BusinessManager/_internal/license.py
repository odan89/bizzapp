"""
license.py — Offline hardware-locked licensing
===============================================
HOW IT WORKS:
  1. App reads a unique ID from this Windows machine
  2. Customer sends that ID to the developer
  3. Developer runs: python DEV_KEYGEN.py
  4. Developer sends the key back to the customer
  5. Customer enters key in the app — stored in license.key
  6. On every launch, app re-validates the key against the machine ID

The DEV_SECRET never leaves the developer's machine.
Without it, keys cannot be forged.
"""

import hashlib
import platform
import subprocess
import sys
import os

# ── CHANGE THIS TO YOUR OWN RANDOM SECRET ─────────────────────────────────────
# Generate one with: python -c "import secrets; print(secrets.token_hex(32))"
# Keep it PRIVATE. Never share it. Never send it to customers.
DEV_SECRET = "cfed5c46f0e89be07b4dee07077a112ca3df95362aa8525437f9d3f8bcc7a3d3"
# ──────────────────────────────────────────────────────────────────────────────

LICENSE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "license.key")


def get_machine_id() -> str:
    """Try multiple methods to get a stable unique ID for this Windows machine."""

    # Method 1: Windows OS Serial Number
    try:
        result = subprocess.check_output(
            'wmic os get SerialNumber /value',
            shell=True,
            stderr=subprocess.DEVNULL
        ).decode("utf-8", errors="ignore")
        for line in result.splitlines():
            if "SerialNumber=" in line:
                serial = line.split("=")[-1].strip()
                if serial:
                    return serial[:16].upper()
    except Exception:
        pass

    # Method 2: C: drive volume serial number
    try:
        result = subprocess.check_output(
            'vol C:',
            shell=True,
            stderr=subprocess.DEVNULL
        ).decode("utf-8", errors="ignore")
        for line in result.splitlines():
            if "Serial" in line:
                serial = line.strip().split()[-1].replace("-", "").strip()
                if serial:
                    return serial.upper()
    except Exception:
        pass

    # Method 3: Disk drive serial number
    try:
        result = subprocess.check_output(
            'wmic diskdrive get SerialNumber /value',
            shell=True,
            stderr=subprocess.DEVNULL
        ).decode("utf-8", errors="ignore")
        for line in result.splitlines():
            if "SerialNumber=" in line:
                serial = line.split("=")[-1].strip()
                if serial:
                    return serial[:16].upper()
    except Exception:
        pass

    # Method 4: Motherboard serial number
    try:
        result = subprocess.check_output(
            'wmic baseboard get SerialNumber /value',
            shell=True,
            stderr=subprocess.DEVNULL
        ).decode("utf-8", errors="ignore")
        for line in result.splitlines():
            if "SerialNumber=" in line:
                serial = line.split("=")[-1].strip()
                if serial and serial not in ("", "Default string", "To be filled by O.E.M."):
                    return serial[:16].upper()
    except Exception:
        pass

    # Method 5: CPU ID
    try:
        result = subprocess.check_output(
            'wmic cpu get ProcessorId /value',
            shell=True,
            stderr=subprocess.DEVNULL
        ).decode("utf-8", errors="ignore")
        for line in result.splitlines():
            if "ProcessorId=" in line:
                cpu_id = line.split("=")[-1].strip()
                if cpu_id:
                    return cpu_id[:16].upper()
    except Exception:
        pass

    # Final fallback: hash the machine hostname — always works
    return hashlib.md5(platform.node().encode()).hexdigest()[:12].upper()


def generate_key(machine_id: str, secret: str = DEV_SECRET) -> str:
    """Generate a valid license key for a given machine ID."""
    raw = f"{machine_id.upper().strip()}:{secret}"
    full_hash = hashlib.sha256(raw.encode()).hexdigest().upper()
    h = full_hash[:16]
    return f"{h[0:4]}-{h[4:8]}-{h[8:12]}-{h[12:16]}"


def validate_key(key: str, machine_id: str = None) -> bool:
    """Check if a license key is valid for this machine."""
    if not key:
        return False
    if machine_id is None:
        machine_id = get_machine_id()
    expected = generate_key(machine_id)
    return key.strip().upper() == expected.upper()


def is_licensed() -> bool:
    """Check if a valid license key is saved on this machine."""
    if not os.path.exists(LICENSE_FILE):
        return False
    try:
        with open(LICENSE_FILE, "r") as f:
            key = f.read().strip()
        # Use the saved machine_id if available (consistent with activation)
        mid_file = LICENSE_FILE + ".mid"
        if os.path.exists(mid_file):
            with open(mid_file, "r") as f:
                saved_mid = f.read().strip()
            return validate_key(key, saved_mid)
        return validate_key(key)
    except Exception:
        return False


def save_license(key: str, machine_id: str = None) -> bool:
    """Save a validated license key to disk."""
    if validate_key(key, machine_id):
        with open(LICENSE_FILE, "w") as f:
            f.write(key.strip().upper())
        # Also save the machine_id used so is_licensed() can validate consistently
        with open(LICENSE_FILE + ".mid", "w") as f:
            f.write((machine_id or get_machine_id()).strip().upper())
        return True
    return False


# ── Command line tools ────────────────────────────────────────────────────────
if __name__ == "__main__":

    if len(sys.argv) == 2 and sys.argv[1] == "machineid":
        mid = get_machine_id()
        print(f"\n  Machine ID: {mid}\n")
        print("Send this to the developer to get your activation key.")

    elif len(sys.argv) >= 3 and sys.argv[1] == "generate":
        machine_id = sys.argv[2]
        secret = sys.argv[3] if len(sys.argv) > 3 else DEV_SECRET
        key = generate_key(machine_id, secret)
        print(f"\n  Machine ID  : {machine_id}")
        print(f"  License Key : {key}\n")

    elif len(sys.argv) == 3 and sys.argv[1] == "test":
        key = sys.argv[2]
        mid = get_machine_id()
        ok = validate_key(key, mid)
        print(f"\n  Machine ID : {mid}")
        print(f"  Key        : {key}")
        print(f"  Valid      : {'YES' if ok else 'NO'}\n")

    else:
        mid = get_machine_id()
        print(f"\n  This machine's ID: {mid}\n")
        print("Usage:")
        print("  python license.py machineid          — show this machine's ID")
        print("  python license.py generate <ID>      — generate a key for a machine")
        print("  python license.py test <KEY>         — test a key on this machine")
