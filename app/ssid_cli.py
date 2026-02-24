#!/usr/bin/env python3
import sys

# Import robusto: funciona si se ejecuta como módulo o script suelto
try:
    from .unifi_api import set_ssid_enabled
except ImportError:
    from unifi_api import set_ssid_enabled


def main() -> int:
    if len(sys.argv) != 4:
        print("Uso: ssid_cli.py <site> <ssid> <on|off>")
        return 1

    site = sys.argv[1]
    ssid = sys.argv[2]
    action = sys.argv[3].lower()

    if action not in ("on", "off"):
        print("Acción inválida. Use 'on' u 'off'.")
        return 1

    enabled = (action == "on")
    ok = set_ssid_enabled(site, ssid, enabled)
    if ok:
        print(f"[OK] SSID '{ssid}' {'ACTIVADA' if enabled else 'DESACTIVADA'} en site '{site}'")
        return 0

    print(f"[ERROR] No se encontró SSID '{ssid}' en site '{site}'.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
