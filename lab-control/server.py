"""Controles de laboratorio limitados al catálogo del proyecto Compose."""
import hmac
import http.client
import json
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

TOKEN = os.getenv("LAB_CONTROL_TOKEN", "lab-local")
PROJECT = os.getenv("LAB_COMPOSE_PROJECT", "coworking-workshop")
CATALOG = "catalog-service"
ACTION_LOCK = threading.Lock()


class DockerConnection(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=12)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect("/var/run/docker.sock")


class ControlError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def docker_request(method, path):
    connection = DockerConnection()
    try:
        connection.request(method, path)
        response = connection.getresponse()
        content = response.read()
        if response.status not in (200, 204, 304):
            raise ControlError(503, "Docker no pudo consultar o modificar el catálogo del laboratorio.")
        return json.loads(content) if content else None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise ControlError(503, "No fue posible conectar con el motor de Docker.") from exc
    finally:
        connection.close()


def inspect_catalog():
    data = docker_request("GET", "/containers/" + CATALOG + "/json")
    labels = data.get("Config", {}).get("Labels", {})
    if labels.get("com.docker.compose.service") != CATALOG or labels.get("com.docker.compose.project") != PROJECT:
        raise ControlError(409, "El contenedor del catálogo no pertenece a este laboratorio.")
    return data


def catalog_state(data):
    state = data.get("State", {})
    if state.get("Restarting"):
        value = "restarting"
    elif state.get("Running") and not state.get("Paused"):
        value = "running"
    else:
        value = "stopped"
    return {"service": CATALOG, "state": value, "can_control": True}


def control_catalog(action=None):
    with ACTION_LOCK:
        inspected = inspect_catalog()
        if action:
            identifier = quote(inspected["Id"], safe="")
            suffix = "?t=5" if action == "stop" else ""
            docker_request("POST", "/containers/" + identifier + "/" + action + suffix)
            inspected = inspect_catalog()
        result = catalog_state(inspected)
        if action:
            result["action"] = action
        return result


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def handle_control(self, action=None):
        if not TOKEN or not hmac.compare_digest(self.headers.get("X-Lab-Token", ""), TOKEN):
            self.reply(403, {"detail": "Acceso de laboratorio no autorizado."})
            return
        try:
            self.reply(200, control_catalog(action))
        except ControlError as exc:
            self.reply(exc.status, {"detail": exc.message})
        except Exception:
            self.reply(503, {"detail": "El controlador del laboratorio no está disponible."})

    def do_GET(self):
        if self.path == "/catalog":
            self.handle_control()
        else:
            self.reply(404, {"detail": "Ruta de laboratorio no disponible."})

    def do_POST(self):
        actions = {"/catalog/start": "start", "/catalog/stop": "stop"}
        if self.path in actions:
            self.handle_control(actions[self.path])
        else:
            self.reply(404, {"detail": "Acción de laboratorio no disponible."})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
