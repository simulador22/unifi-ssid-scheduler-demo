#!/usr/bin/env python3
import sys
import requests
import urllib3

# Import robusto
try:
    from .unifi_api import login, get_wlan_list
except ImportError:
    from unifi_api import login, get_wlan_list

# Desactivar warnings SSL (si UNIFI_VERIFY_SSL=false)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def is_ssid_enabled(site_id, ssid_name):
    """
    Consulta el estado de un SSID en un site dado.
    NO modifica nada en la controladora.
    Devuelve True si está habilitada, False si no lo está o no existe.
    """
    session = requests.Session()
    login(session)

    wlans = get_wlan_list(session, site_id)

    for wlan in wlans:
        nombre = wlan.get("name") or wlan.get("ssid")
        if nombre == ssid_name:
            enabled = bool(wlan.get("enabled", False))
            estado = "ACTIVA" if enabled else "DESACTIVADA"
            print(f"SSID '{ssid_name}' en site '{site_id}': {estado}")
            return enabled

    print(f"No se encontró SSID '{ssid_name}' en site '{site_id}'")
    return False


def main():
    if len(sys.argv) != 3:
        print("Uso: check_ssid_state.py <site_id> <ssid_name>")
        sys.exit(1)

    site_id = sys.argv[1]
    ssid_name = sys.argv[2]
    is_ssid_enabled(site_id, ssid_name)


if __name__ == "__main__":
    raise SystemExit(main())
