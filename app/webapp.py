#!/usr/bin/env python3
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from datetime import datetime, timedelta
import subprocess
import os
import json
import re
from functools import wraps
from ipaddress import ip_address, ip_network

# ---- Imports robustos (funcionan si corrés desde raíz o desde app/) ----
try:
    from .config_demo import SITES, SSIDS
    from .unifi_api import is_ssid_enabled
except ImportError:
    from config_demo import SITES, SSIDS
    from unifi_api import is_ssid_enabled

# RADIUS (opcional)
try:
    from pyrad.client import Client
    from pyrad.dictionary import Dictionary
    from pyrad.packet import AccessRequest, AccessAccept
except Exception:
    Client = None
    Dictionary = None
    AccessRequest = None
    AccessAccept = None


# ======================
# Config por entorno
# ======================

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# Paths (por defecto relativos al repo)
SSID_CLI_PATH = os.getenv("SSID_CLI_PATH", os.path.join(os.path.dirname(__file__), "ssid_cli.py"))
SCHEDULES_FILE = os.getenv("SCHEDULES_FILE", os.path.join(BASE_DIR, "data", "schedules.jsonl"))

# Seguridad sesión Flask
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "change-me")

# Filtro por subred (opcional)
ENABLE_NET_FILTER = os.getenv("ENABLE_NET_FILTER", "false").lower() in ("1", "true", "yes", "y")
ALLOWED_NET_STR = os.getenv("ALLOWED_NET", "127.0.0.1/32")  # demo: solo localhost
ALLOWED_NET = ip_network(ALLOWED_NET_STR)

# RADIUS (opcional; demo por defecto)
USE_RADIUS = os.getenv("USE_RADIUS", "false").lower() in ("1", "true", "yes", "y")
RADIUS_SERVER = os.getenv("RADIUS_SERVER", "127.0.0.1")
RADIUS_AUTH_PORT = int(os.getenv("RADIUS_AUTH_PORT", "1812"))
RADIUS_ACCT_PORT = int(os.getenv("RADIUS_ACCT_PORT", "1813"))
RADIUS_SECRET = os.getenv("RADIUS_SECRET", "change-me")
RADIUS_DICTIONARY = os.getenv("RADIUS_DICTIONARY", os.path.join(BASE_DIR, "dictionary"))
NAS_IP_ADDRESS = os.getenv("NAS_IP_ADDRESS", "127.0.0.1")


# ======================
# App
# ======================

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
app.permanent_session_lifetime = timedelta(minutes=10)


# ======================
# Auth
# ======================

def autenticar_usuario_radius(usuario: str, contraseña: str) -> bool:
    """
    Auth modo demo:
      - Si USE_RADIUS=false (default), acepta cualquier usuario/clave no vacíos.
    Auth real:
      - Si USE_RADIUS=true, intenta autenticar contra RADIUS (requiere pyrad).
    """
    usuario = (usuario or "").strip()
    contraseña = contraseña or ""

    # Modo demo (para repo público)
    if not USE_RADIUS:
        return bool(usuario) and bool(contraseña)

    # Modo RADIUS real
    if Client is None or Dictionary is None:
        app.logger.error("USE_RADIUS=true pero pyrad no está instalado.")
        return False

    try:
        radius_dictionary = Dictionary(RADIUS_DICTIONARY)

        client = Client(
            server=RADIUS_SERVER,
            authport=RADIUS_AUTH_PORT,
            acctport=RADIUS_ACCT_PORT,
            secret=RADIUS_SECRET.encode(),
            dict=radius_dictionary
        )

        req = client.CreateAuthPacket(code=AccessRequest, User_Name=usuario)
        req["User-Password"] = req.PwCrypt(contraseña)
        req["NAS-IP-Address"] = NAS_IP_ADDRESS

        reply = client.SendPacket(req)
        return reply.code == AccessAccept

    except Exception as e:
        app.logger.exception(f"Error RADIUS: {e}")
        return False


def login_requerido(f):
    @wraps(f)
    def decorada(*args, **kwargs):
        if "usuario" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorada


@app.before_request
def extender_tiempo_sesion():
    if "usuario" in session:
        session.permanent = True
        session.modified = True


@app.before_request
def limitar_por_subred():
    """
    (Opcional) limitar acceso por subred.
    Por defecto está deshabilitado en el repo público (ENABLE_NET_FILTER=false).
    """
    if not ENABLE_NET_FILTER:
        return

    remote = request.headers.get("X-Forwarded-For", request.remote_addr)
    remote_ip_str = (remote or "").split(",")[0].strip()

    try:
        client_ip = ip_address(remote_ip_str)
    except ValueError:
        abort(403)

    if client_ip not in ALLOWED_NET:
        abort(403)


# ======================
# Schedules / AT jobs
# ======================

def program_at_job(site_id: str, ssid: str, action: str, when_dt: datetime):
    """
    Crea un job 'at' que ejecuta ssid_cli.py en el momento indicado.
    Devuelve el ID del job de 'at' (string) o None si no se pudo parsear.
    """
    cmd = f"{SSID_CLI_PATH} {site_id} '{ssid}' {action}"
    at_time = when_dt.strftime("%Y%m%d%H%M")  # AAAAMMDDHHMM

    full_cmd = f"echo '{cmd}' | at -t {at_time}"
    result = subprocess.run(
        full_cmd,
        shell=True,
        check=True,
        capture_output=True,
        text=True
    )

    salida = (result.stdout or "") + (result.stderr or "")
    m = re.search(r"job\s+(\d+)\s+at", salida)
    if m:
        return m.group(1)
    return None


def guardar_programacion(ticket, site_label, site_id, ssid, start_dt, end_dt, job_on, job_off):
    registro = {
        "ticket": ticket,
        "site_label": site_label,
        "site_id": site_id,
        "ssid": ssid,
        "start": start_dt.isoformat(),
        "end": end_dt.isoformat(),
        "job_on": job_on,
        "job_off": job_off,
        "created_at": datetime.now().isoformat(),
    }

    os.makedirs(os.path.dirname(SCHEDULES_FILE), exist_ok=True)
    try:
        with open(SCHEDULES_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro) + "\n")
    except IOError:
        pass


def cargar_programaciones():
    programaciones = []
    if not os.path.exists(SCHEDULES_FILE):
        return programaciones

    ahora = datetime.now()

    try:
        with open(SCHEDULES_FILE, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue

                try:
                    data = json.loads(linea)
                except ValueError:
                    continue

                try:
                    start_dt = datetime.fromisoformat(data.get("start"))
                    end_dt = datetime.fromisoformat(data.get("end"))
                except Exception:
                    continue

                if end_dt <= ahora:
                    continue

                programaciones.append({
                    "ticket": data.get("ticket", ""),
                    "site_label": data.get("site_label", ""),
                    "ssid": data.get("ssid", ""),
                    "start_display": start_dt.strftime("%Y-%m-%d %H:%M"),
                    "end_display": end_dt.strftime("%Y-%m-%d %H:%M"),
                    "start_iso": data.get("start"),
                    "end_iso": data.get("end"),
                    "job_on": data.get("job_on"),
                    "job_off": data.get("job_off"),
                })
    except IOError:
        pass

    programaciones.sort(key=lambda r: r["start_display"])
    return programaciones


# ======================
# Rutas
# ======================

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if autenticar_usuario_radius(username, password):
            session["usuario"] = username
            session.permanent = True
            return redirect(url_for("schedule"))
        else:
            error = "Credenciales inválidas o error de autenticación."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
@login_requerido
def schedule():
    if request.method == "POST":
        selected_sites = request.form.getlist("sites")
        ssid = request.form.get("ssid")
        ticket = request.form.get("ticket", "").strip()
        start_str = request.form.get("start_datetime")
        end_str = request.form.get("end_datetime")

        if not selected_sites:
            flash("Debes seleccionar al menos un site.", "error")
            return redirect(url_for("schedule"))

        if not ssid:
            flash("Debes seleccionar una red (SSID).", "error")
            return redirect(url_for("schedule"))

        if not ticket:
            flash("Debes ingresar un identificador (ej: ticket / request ID).", "error")
            return redirect(url_for("schedule"))

        if not start_str or not end_str:
            flash("Debes ingresar fecha y hora de inicio y fin.", "error")
            return redirect(url_for("schedule"))

        try:
            start_dt = datetime.strptime(start_str, "%Y-%m-%dT%H:%M")
            end_dt = datetime.strptime(end_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            flash("Formato de fecha/hora inválido.", "error")
            return redirect(url_for("schedule"))

        if end_dt <= start_dt:
            flash("La fecha/hora de fin debe ser posterior a la de inicio.", "error")
            return redirect(url_for("schedule"))

        # Verificar si el SSID ya está activado (no bloquea si hay error consultando)
        conflictos = []
        for site_label in selected_sites:
            site_id = SITES.get(site_label)
            if not site_id:
                continue

            estado = is_ssid_enabled(site_id, ssid)
            if estado is None:
                app.logger.warning(f"No se pudo verificar estado SSID='{ssid}' site='{site_id}' label='{site_label}'")
                continue
            if estado is True:
                conflictos.append(site_label)

        if conflictos:
            flash(
                f"La red '{ssid}' ya se encuentra activada en: {', '.join(conflictos)}. "
                "No se creó la programación.",
                "error"
            )
            return redirect(url_for("schedule"))

        # Crear jobs + guardar
        for site_label in selected_sites:
            site_id = SITES.get(site_label)
            if not site_id:
                continue

            try:
                job_on = program_at_job(site_id, ssid, "on", start_dt)
                job_off = program_at_job(site_id, ssid, "off", end_dt)

                guardar_programacion(ticket, site_label, site_id, ssid, start_dt, end_dt, job_on, job_off)

            except subprocess.CalledProcessError as e:
                flash(f"Error al programar at para {site_label}: {e}", "error")
                continue

        flash("Programación creada correctamente.", "success")
        return redirect(url_for("schedule"))

    programaciones = cargar_programaciones()
    return render_template(
        "schedule.html",
        sites=list(SITES.keys()),
        ssids=SSIDS,
        schedules=programaciones,
        usuario=session.get("usuario")
    )


@app.route("/cancel", methods=["POST"])
@login_requerido
def cancel_schedule():
    ticket = request.form.get("ticket", "")
    site_label = request.form.get("site_label", "")
    ssid = request.form.get("ssid", "")
    start_iso = request.form.get("start_iso", "")
    end_iso = request.form.get("end_iso", "")
    job_on = request.form.get("job_on", "")
    job_off = request.form.get("job_off", "")

    now = datetime.now()
    try:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = datetime.fromisoformat(end_iso)
    except Exception:
        start_dt = None
        end_dt = None

    # 1) Cancelar jobs
    for job_id in (job_on, job_off):
        if job_id:
            try:
                subprocess.run(["atrm", job_id], check=False)
            except Exception:
                pass

    # 2) Si estamos dentro del intervalo -> apagar ahora mismo
    if start_dt and end_dt and start_dt <= now <= end_dt:
        site_id = SITES.get(site_label)
        if site_id:
            try:
                subprocess.run([SSID_CLI_PATH, site_id, ssid, "off"], check=False)
            except Exception:
                pass

    # 3) Reescribir schedules.jsonl excluyendo esta programación
    if os.path.exists(SCHEDULES_FILE):
        tmp_file = SCHEDULES_FILE + ".tmp"
        try:
            with open(SCHEDULES_FILE, "r", encoding="utf-8") as fin, open(tmp_file, "w", encoding="utf-8") as fout:
                for linea in fin:
                    linea = linea.strip()
                    if not linea:
                        continue
                    try:
                        data = json.loads(linea)
                    except ValueError:
                        fout.write(linea + "\n")
                        continue

                    if (data.get("ticket") == ticket and
                        data.get("site_label") == site_label and
                        data.get("ssid") == ssid and
                        data.get("start") == start_iso and
                        data.get("end") == end_iso):
                        continue

                    fout.write(json.dumps(data) + "\n")

            os.replace(tmp_file, SCHEDULES_FILE)
            flash("Programación cancelada correctamente.", "success")
        except IOError:
            flash("Error al actualizar el archivo de programaciones.", "error")

    return redirect(url_for("schedule"))


if __name__ == "__main__":
    # Para demo local. En prod podés correr con gunicorn/uwsgi/systemd.
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
