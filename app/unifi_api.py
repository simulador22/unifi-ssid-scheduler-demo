# app/unifi_api.py
import os
import sys
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _env(name: str, default: str = None, required: bool = False) -> str:
    v = os.getenv(name, default)
    if required and (v is None or str(v).strip() == ""):
        raise RuntimeError(f"Falta variable de entorno requerida: {name}")
    return v


# ====== CONFIGURACIÓN UNIFI (POR ENV VARS) ======
HOST = _env("UNIFI_HOST", required=True)  # Ej: https://unifi.example.local:8443
USERNAME = _env("UNIFI_USERNAME", required=True)
PASSWORD = _env("UNIFI_PASSWORD", required=True)
VERIFY_SSL = _env("UNIFI_VERIFY_SSL", "false").lower() in ("1", "true", "yes", "y")
# ==============================================


def login(session: requests.Session) -> None:
    """Inicia sesión en la controladora UniFi."""
    url = f"{HOST}/api/login"
    payload = {"username": USERNAME, "password": PASSWORD}
    r = session.post(url, json=payload, verify=VERIFY_SSL)
    if r.status_code != 200:
        raise RuntimeError(f"No se pudo iniciar sesión en UniFi: {r.status_code} {r.text}")


def get_wlan_list(session: requests.Session, site: str):
    """Devuelve la lista de WLANs (SSIDs) de un site."""
    url = f"{HOST}/api/s/{site}/rest/wlanconf"
    r = session.get(url, verify=VERIFY_SSL)
    if r.status_code != 200:
        raise RuntimeError(f"No se pudo obtener WLANs del site '{site}': {r.status_code} {r.text}")
    data = r.json()
    return data.get("data", [])


def update_wlan(session: requests.Session, site: str, wlan_id: str, data: dict) -> None:
    """Actualiza una WLAN concreta."""
    url = f"{HOST}/api/s/{site}/rest/wlanconf/{wlan_id}"
    r = session.put(url, json=data, verify=VERIFY_SSL)
    if r.status_code != 200:
        raise RuntimeError(f"No se pudo actualizar WLAN '{wlan_id}' en site '{site}': {r.status_code} {r.text}")


def set_ssid_enabled(site: str, ssid_name: str, enabled: bool) -> bool:
    """
    Activa o desactiva un SSID por nombre en un site dado.
    Devuelve True si lo encontró y actualizó, False si no encontró la SSID.
    """
    session = requests.Session()
    login(session)

    wlans = get_wlan_list(session, site)

    for wlan in wlans:
        if wlan.get("name") == ssid_name:
            wlan["enabled"] = enabled
            update_wlan(session, site, wlan["_id"], wlan)
            return True

    return False


def is_ssid_enabled(site: str, ssid_name: str):
    """
    Consulta el estado de un SSID en un site dado.

    Devuelve:
      True  -> existe y está habilitada
      False -> existe pero está deshabilitada, o no existe
      None  -> error consultando la controladora
    """
    try:
        session = requests.Session()
        login(session)

        wlans = get_wlan_list(session, site)
        for wlan in wlans:
            nombre = wlan.get("name") or wlan.get("ssid")
            if nombre == ssid_name:
                return bool(wlan.get("enabled", False))

        return False

    except Exception as e:
        print(f"[ERROR] (is_ssid_enabled) {e}")
        return None
