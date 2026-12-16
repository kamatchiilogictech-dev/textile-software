import hashlib
import os
import platform
import subprocess
import uuid


def _get_windows_id():
    # MachineGuid is created when Windows is installed and does not change
    # on restart, network changes, VPN, docker, USB adapters, etc.
    try:
        import winreg
        # 64-bit view so a 32-bit Python/exe reads the same value
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        )
        guid, _ = winreg.QueryValueEx(key, "MachineGuid")
        winreg.CloseKey(key)
        if guid and str(guid).strip():
            return str(guid).strip()
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            "wmic csproduct get uuid", shell=True, stderr=subprocess.DEVNULL
        ).decode(errors="ignore")
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if len(lines) >= 2:
            return lines[1]
    except Exception:
        pass
    return None


def _get_linux_id():
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            if os.path.exists(path):
                with open(path, "r") as f:
                    val = f.read().strip()
                    if val:
                        return val
        except Exception:
            pass
    return None


def _get_mac_id():
    try:
        out = subprocess.check_output(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"]
        ).decode(errors="ignore")
        for line in out.splitlines():
            if "IOPlatformUUID" in line:
                return line.split('"')[-2].strip()
    except Exception:
        pass
    return None


def get_hardware_id():
    system = platform.system()
    if system == "Windows":
        hw_id = _get_windows_id()
    elif system == "Linux":
        hw_id = _get_linux_id()
    elif system == "Darwin":
        hw_id = _get_mac_id()
    else:
        hw_id = None
    return hw_id or platform.node()


def get_machine_id():
    """Stable machine ID (same after every restart). Use this for NEW licences."""
    return hashlib.sha256(get_hardware_id().encode()).hexdigest()


def get_legacy_machine_id():
    """Old unstable formula (hostname + processor + MAC). Kept only so licences
    already issued with it still validate whenever the values happen to match."""
    raw = (
        platform.node()
        + platform.system()
        + platform.processor()
        + str(uuid.getnode())
    )
    return hashlib.sha256(raw.encode()).hexdigest()


if __name__ == "__main__":
    print(get_machine_id())