from __future__ import annotations

import argparse
import base64
import ctypes
import datetime as dt
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ADB = Path(os.environ.get("JIO_TV_ADB", "adb"))
SERIAL = os.environ.get("JIO_TV_SERIAL", "")
ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ["LOCALAPPDATA"]) / "JioTVDashboard"
PORT = 8743
MAX_FILE = 64 * 1024 * 1024
APPS = {
    "Projectivy": ("com.spocky.projengmenu", ".ui.home.MainActivity"),
    "TV Bro": ("com.phlox.tvwebbrowser", ".activity.main.MainActivity"),
    "NetMirrorTV": ("app.netmirror.newtv", ".MainActivity"),
    "Litube": ("com.hhst.litube", "com.hhst.youtubelite.home.HomeActivity"),
    "Aptoide TV": ("cm.aptoidetv.pt", ".activity.MainActivity"),
    "Helea Smart": ("com.helea.tech", "com.smart.ThingSplashActivity"),
    "ezyKam+": ("com.cpplusworld.ezykamp", "com.smart.ThingSplashActivity"),
}
KEYS = {"home": "KEYCODE_HOME", "back": "KEYCODE_BACK", "up": "KEYCODE_DPAD_UP",
        "down": "KEYCODE_DPAD_DOWN", "left": "KEYCODE_DPAD_LEFT",
        "right": "KEYCODE_DPAD_RIGHT", "select": "KEYCODE_DPAD_CENTER"}
LOCK = threading.Lock()


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protect(data, decrypt=False):
    """Use Windows DPAPI with the current Windows account."""
    raw = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt = ctypes.windll.crypt32
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise OSError("Windows could not read the dashboard sign-in")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(target.data, ctypes.c_void_p))


def password():
    STATE.mkdir(exist_ok=True)
    path = STATE / "password.bin"
    try:
        with path.open("xb") as stream:
            stream.write(protect(secrets.token_urlsafe(21).encode()))
    except FileExistsError:
        pass
    return protect(path.read_bytes(), decrypt=True)


def certificate(bind):
    cert_path = STATE / "dashboard-cert.pem"
    key_path = STATE / "dashboard-key.pem"
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Jio TV Dashboard")])
    sans = x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(bind))])
    now = dt.datetime.now(dt.timezone.utc)
    if cert_path.exists() and key_path.exists():
        old = x509.load_pem_x509_certificate(cert_path.read_bytes())
        if (old.extensions.get_extension_for_class(x509.SubjectAlternativeName).value == sans
                and old.not_valid_after_utc > now + dt.timedelta(days=1)):
            return cert_path, key_path
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=365)).add_extension(sans, critical=False)
            .sign(key, hashes.SHA256()))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def adb(*args, timeout=9):
    result = subprocess.run([str(ADB), "-s", SERIAL, *args], capture_output=True,
                            text=True, timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or "ADB command failed")
    return result.stdout.strip()


def verify_tv():
    if adb("get-state") != "device" or adb("shell", "getprop", "ro.product.model") != "JMSD200A":
        raise RuntimeError("The authorized JMSD200A is unavailable")


def tv_status():
    try:
        verify_tv()
        output = adb("shell", "pm list packages -3; settings get global private_dns_mode; "
                     "settings get global private_dns_specifier; grep MemAvailable /proc/meminfo")
        packages = {line.removeprefix("package:") for line in output.splitlines() if line.startswith("package:")}
        memory = re.search(r"MemAvailable:\s+(\d+)", output)
        return {"connected": True, "device": "JMSD200A", "address": SERIAL,
                "apps": [name for name, (pkg, _) in APPS.items() if pkg in packages],
                "filtering": "hostname\n" + "dns.adguard-dns.com" in output,
                "memory": int(memory[1]) // 1024 if memory else None}
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        return {"connected": False, "device": "JMSD200A", "address": SERIAL, "error": str(exc)}


class Dashboard(BaseHTTPRequestHandler):
    server_version = "TV Dashboard"
    sys_version = ""

    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def reply(self, code, body=None, kind="application/json", headers=None):
        if body is None:
            body = b""
        elif isinstance(body, dict):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        try:
            client = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            self.reply(403)
            return False
        if client not in self.server.network or self.headers.get("Host") != self.server.host_header:
            self.reply(403)
            return False
        offered = self.headers.get("Authorization", "").encode()
        if not hmac.compare_digest(offered, self.server.authorization):
            self.reply(401, headers={"WWW-Authenticate": 'Basic realm="Jio TV Dashboard"'})
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/ui.js": ("ui.js", "text/javascript; charset=utf-8"),
                  "/ui.css": ("ui.css", "text/css; charset=utf-8")}
        if self.path == "/api/status":
            self.reply(200, tv_status())
        elif self.path in static:
            filename, kind = static[self.path]
            self.reply(200, (ROOT / filename).read_bytes(), kind)
        else:
            self.reply(404)

    def do_POST(self):
        if not self.authorized():
            return
        if self.headers.get("Origin") != "https://" + self.server.host_header:
            self.reply(403, {"error": "Open the dashboard directly to send commands."})
            return
        if self.path not in ("/api/command", "/api/upload"):
            self.reply(404)
            return
        if not LOCK.acquire(blocking=False):
            self.reply(409, {"error": "Another TV action is in progress."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            limit = MAX_FILE if self.path == "/api/upload" else 2048
            if not 0 < length <= limit:
                self.reply(413, {"error": "The request exceeds the allowed size."})
                return
            if self.path == "/api/upload":
                verify_tv()
                self.upload(length)
                return
            if self.headers.get_content_type() != "application/json":
                self.reply(415)
                return
            command = json.loads(self.rfile.read(length))
            if not isinstance(command, dict):
                raise ValueError("Invalid command")
            if command == {"reconnect": True}:
                result = adb("connect", SERIAL, timeout=12)
                if "unable" in result or "failed" in result:
                    raise RuntimeError(result)
                verify_tv()
                self.reply(200, {"ok": True})
                return
            verify_tv()
            key, name = command.get("key"), command.get("app")
            if isinstance(key, str) and key in KEYS:
                adb("shell", "input", "keyevent", KEYS[key])
            elif isinstance(name, str) and name in APPS:
                pkg, activity = APPS[name]
                result = adb("shell", "am", "start", "-n", f"{pkg}/{activity}")
                if "Error" in result:
                    raise RuntimeError(result)
            else:
                raise ValueError("Unknown TV command")
            self.reply(200, {"ok": True})
        except (ValueError, TypeError):
            self.reply(400, {"error": "Invalid request."})
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            self.reply(502, {"error": str(exc)})
        finally:
            LOCK.release()

    def upload(self, length):
        name = unquote(self.headers.get("X-File-Name", ""))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,99}", name) or name.endswith((".", " ")):
            raise ValueError("Invalid file name")
        unique = secrets.token_hex(6)
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory) / "upload"
            with local.open("wb") as stream:
                remaining = length
                while remaining:
                    chunk = self.rfile.read(min(remaining, 65536))
                    if not chunk:
                        raise ValueError("Incomplete upload")
                    stream.write(chunk)
                    remaining -= len(chunk)
            adb("shell", "mkdir", "-p", "/sdcard/Download/TV-Dashboard")
            # Final names contain only safe ASCII shell characters; spaces are replaced.
            final = "/sdcard/Download/TV-Dashboard/" + unique + "-" + name.replace(" ", "_")
            stage = "/data/local/tmp/jio-dashboard-" + unique
            try:
                adb("push", str(local), stage, timeout=180)
                adb("shell", "mv", stage, "'" + final + "'")
            finally:
                try:
                    adb("shell", "rm", "-f", stage)
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    pass
        self.reply(200, {"path": final})


class LANServer(ThreadingHTTPServer):
    def process_request_thread(self, request, client_address):
        request.settimeout(10)
        try:
            secured = self.tls.wrap_socket(request, server_side=True)
        except OSError:
            request.close()
            return
        super().process_request_thread(secured, client_address)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default=os.environ.get("JIO_TV_BIND"))
    parser.add_argument("--serial", default=os.environ.get("JIO_TV_SERIAL"),
                        help="authorized ADB endpoint, for example 192.168.1.50:5555")
    parser.add_argument("--adb", default=os.environ.get("JIO_TV_ADB", "adb"), help="ADB executable path")
    parser.add_argument("--allow-network", default=os.environ.get("JIO_TV_ALLOW_NETWORK"),
                        help="IPv4 CIDR allowed to use the dashboard (defaults to the bind IP's /24)")
    parser.add_argument("--show-password", action="store_true")
    options = parser.parse_args()
    if not options.bind or not options.serial:
        parser.error("set JIO_TV_BIND and JIO_TV_SERIAL, or pass --bind and --serial")
    global ADB, SERIAL
    ADB = Path(options.adb)
    SERIAL = options.serial
    secret = password()
    if options.show_password:
        print("Username: tv\nPassword:", secret.decode())
        return
    bind = ipaddress.IPv4Address(options.bind)
    if not bind.is_private:
        parser.error("Bind to a private IPv4 address")
    try:
        network = ipaddress.ip_network(options.allow_network or f"{bind}/24", strict=False)
    except ValueError as exc:
        parser.error(f"Invalid --allow-network: {exc}")
    if network.version != 4 or not network.is_private:
        parser.error("--allow-network must be a private IPv4 subnet")
    if bind not in network:
        parser.error("The bind IP must be inside --allow-network")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(*certificate(str(bind)))
    with LANServer((str(bind), PORT), Dashboard) as server:
        server.host_header = f"{bind}:{PORT}"
        server.network = network
        server.authorization = b"Basic " + base64.b64encode(b"tv:" + secret)
        server.tls = context
        server.serve_forever()


if __name__ == "__main__":
    main()
