"""Olvasási célú helyi hálózati nézet a tényleges MQTT-napló alapján."""
import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit
from .experiment import DEFAULT, baseline_settings, save, validate
from .configuration import validate_config
from .automatic import AutomatedTests

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


class LiveState:
    def __init__(self, run_id, config=None):
        self.lock = threading.Lock()
        self.run_id = run_id
        self.config = validate_config(dict(config) if config is not None else json.loads((ROOT / "config.json").read_text(encoding="utf-8")))
        self.baseline = baseline_settings(self.config)
        self.last_state_sample = -1
        self.last_air_sample = -1
        self.last_air_monotonic = None
        self.seen_events = set()
        self.data = {"run_id": run_id, "status": "indul", "time_s": 0, "air_c": None,
                     "cooling": None, "entered": 0, "exited": 0, "batches": {},
                     "last_exit_c": None, "energy_kwh": 0, "history": deque(maxlen=600),
                     "last_received": None, "error": None, "requested_cooling": None,
                     "experiment": dict(self.baseline), "events": deque(maxlen=30),
                     "exits": deque(maxlen=20), "outside": 0, "switches": 0,
                     "control_history": deque(maxlen=600), "missing_state_samples": 0}

    def consume(self, item):
        topic, payload = item["topic"], item["payload"]
        if payload.get("run_id") != self.run_id:
            return
        with self.lock:
            data = self.data
            if topic.endswith("/telemetry/air"):
                if payload["sample_id"] <= self.last_air_sample:
                    return
                self.last_air_sample = payload["sample_id"]
                self.last_air_monotonic = time.monotonic()
                data["last_received"] = time.time()
                data["air_c"] = payload["temperature_c"]
                data["time_s"] = payload["sim_time_s"]
                data["history"].append([payload["sim_time_s"], payload["temperature_c"]])
                data["status"] = "fut"
            elif topic.endswith("/state/cooling"):
                if payload["sample_id"] <= self.last_state_sample:
                    return
                data["missing_state_samples"] += max(0, payload["sample_id"] - self.last_state_sample - 1)
                self.last_state_sample = payload["sample_id"]
                if data["cooling"] is not None and data["cooling"] != payload["cooling"]:
                    data["switches"] += 1
                data["cooling"] = payload["cooling"]
                data["requested_cooling"] = payload.get("requested_cooling", payload["cooling"])
                data["control_history"].append([payload.get("sim_time_s", data["time_s"]), data["requested_cooling"], data["cooling"]])
                c = self.config
                data["energy_kwh"] += (c["fan_w"] + c["cooling_capacity_w"] * payload["cooling"] / c["cop"]) / 3600000
            elif topic.endswith("/events/batch"):
                event_key = (payload["id"], payload["event"])
                if event_key in self.seen_events:
                    return
                self.seen_events.add(event_key)
                if payload["event"] == "enter":
                    data["batches"][payload["id"]] = payload["sim_time_s"]
                    data["entered"] += 1
                elif payload["event"] == "exit":
                    data["batches"].pop(payload["id"], None)
                    data["exited"] += 1
                    data["last_exit_c"] = payload["temperature_c"]
                    data["outside"] += int(not 17 <= payload["temperature_c"] <= 21)
                    data["exits"].append({"id": payload["id"], "time_s": payload["sim_time_s"], "temperature_c": payload["temperature_c"]})
                data["events"].append({"time_s": payload["sim_time_s"], "message":
                    ("Tétel belépett: " if payload["event"] == "enter" else "Tétel kilépett: ") + payload["id"]})
            elif topic.endswith("/events/experiment"):
                data["experiment"] = payload["settings"]
                settings = payload["settings"]
                labels = []
                if settings["ambient_c"] != self.baseline["ambient_c"]: labels.append(f"környezet: {settings['ambient_c']} °C")
                if settings["sensor_bias_c"] != 0: labels.append(f"érzékelőeltolódás: {settings['sensor_bias_c']:+g} °C")
                if settings["cooling_fault"]: labels.append("hűtő kiesése")
                message = "Aktív: " + ", ".join(labels) if labels else "Zavarok alaphelyzetben"
                data["events"].append({"time_s": payload["sim_time_s"], "message": message})
            elif topic.endswith("/events/alert") and payload.get("type") == "actuator_mismatch":
                event_key = ("alert", payload["type"], payload.get("state"), payload["sim_time_s"])
                if event_key in self.seen_events:
                    return
                self.seen_events.add(event_key)
                label = "RIASZTÁS: eltér a kért és a szimulált hűtés" if payload.get("state") == "active" else "Riasztás megszűnt: a kért és az alkalmazott hűtés egyezik"
                data["events"].append({"time_s": payload["sim_time_s"], "message": label})
            elif topic.endswith("/events/alert") and payload.get("type") == "command_timeout":
                event_key = ("alert", payload["type"], payload.get("state"), payload["sim_time_s"])
                if event_key in self.seen_events:
                    return
                self.seen_events.add(event_key)
                label = "RIASZTÁS: parancs nem érkezett, szimulált hűtés 0%" if payload.get("state") == "active" else "Parancskapcsolat helyreállt"
                data["events"].append({"time_s": payload["sim_time_s"], "message": label})
            elif topic.endswith("/events/run") and payload.get("event") == "end":
                data["status"] = "befejezve"

    def snapshot(self):
        with self.lock:
            data = dict(self.data)
            data["history"] = list(data["history"])
            data["control_history"] = list(data["control_history"])
            data["batches"] = dict(data["batches"])
            data["events"] = list(data["events"])
            data["exits"] = list(data["exits"])
            last_air_monotonic = self.last_air_monotonic
        data["age_s"] = None if last_air_monotonic is None else max(0, time.monotonic() - last_air_monotonic)
        return data


def follow_log(state, process, path):
    while not path.exists() and process.poll() is None:
        time.sleep(0.1)
    if path.exists():
        with path.open("rb") as stream:
            pending = b""
            while True:
                line = stream.readline()
                if line:
                    pending += line
                    if not pending.endswith(b"\n"):
                        continue
                    try:
                        state.consume(json.loads(pending))
                    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
                        pass
                    pending = b""
                elif process.poll() is not None:
                    break
                else:
                    time.sleep(0.1)
    if process.poll() != 0:
        with state.lock:
            state.data["status"] = "hiba"
            state.data["error"] = "A szimuláció leállt. Részletek a konzolon."


def main():
    parser = argparse.ArgumentParser(description="Csokimentő telefonos, helyi nézete")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--strategy", choices=("fixed", "feedback"), default="feedback")
    parser.add_argument("--duration", type=int, default=2100)
    args = parser.parse_args()
    token = secrets.token_urlsafe(18)
    prefix = "/" + token + "/"
    session_lock = threading.RLock()
    session = {"state": None, "process": None, "settings": dict(DEFAULT), "control_file": None, "strategy": args.strategy}
    autotests = AutomatedTests(ROOT)

    def start_run(strategy):
        if strategy not in ("fixed", "feedback"):
            raise ValueError("Ismeretlen stratégia")
        with session_lock:
            config = validate_config(json.loads((ROOT / "config.json").read_text(encoding="utf-8")))
            settings = baseline_settings(config)
            previous = session["process"]
            if previous is not None and previous.poll() is None:
                previous.terminate()
                previous.wait(timeout=10)
            run_id = uuid.uuid4().hex[:12]
            out = ROOT / "results" / run_id
            out.mkdir(parents=True)
            control = out / "manual.json"
            save(control, settings)
            config_path = out / "input_config.json"
            with config_path.open("x", encoding="utf-8") as file:
                json.dump(config, file, ensure_ascii=False, indent=2)
            state = LiveState(run_id, config)
            process = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "csokimento", "--run-id", run_id,
                                        "--strategy", strategy, "--duration", str(args.duration), "--delay", "0.2",
                                        "--config", str(config_path), "--control-file", str(control)], cwd=ROOT, stdout=subprocess.DEVNULL)
            session.update(state=state, process=process, settings=settings, baseline=dict(settings), control_file=control, strategy=strategy)
            threading.Thread(target=follow_log, args=(state, process, out / "mqtt.jsonl"), daemon=True).start()

    def state_snapshot():
        with session_lock:
            result = session["state"].snapshot()
            result["strategy"] = session["strategy"]
            result["duration_s"] = args.duration
            result["model_config"] = {k: session["state"].config[k] for k in ("residence_s", "arrival_interval_s", "inlet_product_c", "sensor_noise_sd_c")}
            result["requested_experiment"] = dict(session["settings"])
            result["baseline_experiment"] = dict(session["baseline"])
        result["tests"] = autotests.snapshot()
        return result

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = urlsplit(self.path).path
            if route == prefix + "api/state":
                content = json.dumps(state_snapshot(), ensure_ascii=False).encode("utf-8")
                media = "application/json; charset=utf-8"
            elif route in (prefix, prefix + "index.html", prefix + "app.js", prefix + "style.css",
                           prefix + "assets/cooling-line.png", prefix + "assets/chocolate-bar.png"):
                name = "index.html" if route == prefix else route[len(prefix):]
                content = (WEB / name).read_bytes()
                media = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
                         "style.css": "text/css; charset=utf-8", "assets/cooling-line.png": "image/png",
                         "assets/chocolate-bar.png": "image/png"}[name]
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            route = urlsplit(self.path).path
            if route != prefix + "api/action":
                self.send_error(404)
                return
            origin = self.headers.get("Origin")
            if origin != f"http://127.0.0.1:{args.port}" or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 1024:
                    raise ValueError("Hibás kérésméret")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict) or set(request) not in ({"action"}, {"action", "settings"}):
                    raise ValueError("Hibás kérés")
                action = request["action"]
                if (action == "set_experiment") != ("settings" in request):
                    raise ValueError("Hibás kérés")
                if action == "set_experiment":
                    settings = validate(request["settings"])
                    with session_lock:
                        if session["process"].poll() is not None:
                            raise ValueError("A futás véget ért. Indíts új futást.")
                        save(session["control_file"], settings)
                        session["settings"] = settings
                elif action in ("start_fixed", "start_feedback"):
                    start_run(action.removeprefix("start_"))
                elif action in ("warm", "normal", "sensor_on", "sensor_off", "cooler_on", "cooler_off", "reset"):
                    with session_lock:
                        if session["process"].poll() is not None:
                            raise ValueError("A futás véget ért. Indíts új futást.")
                        settings = dict(session["settings"])
                        if action == "warm": settings["ambient_c"] = 32
                        if action == "normal": settings["ambient_c"] = session["baseline"]["ambient_c"]
                        if action == "sensor_on": settings["sensor_bias_c"] = 2
                        if action == "sensor_off": settings["sensor_bias_c"] = 0
                        if action == "cooler_on": settings["cooling_fault"] = True
                        if action == "cooler_off": settings["cooling_fault"] = False
                        if action == "reset": settings = dict(session["baseline"])
                        save(session["control_file"], settings)
                        session["settings"] = settings
                elif action in ("test_suite", "compare", "compare_scenario"):
                    with session_lock:
                        settings = session["state"].snapshot()["experiment"]
                    autotests.start(action, settings)
                else:
                    raise ValueError("Ismeretlen művelet")
                response, status = {"ok": True}, 200
            except (ValueError, TypeError, json.JSONDecodeError, RuntimeError) as error:
                response, status = {"error": str(error)}, 400
            content = json.dumps(response, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format, *args):
            return  # A személyes megtekintési link nem kerül hozzáférési naplóba.

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    start_run(args.strategy)
    print("\nCsokimentő helyi megtekintés", flush=True)
    print(f"Ezen a gépen: http://127.0.0.1:{args.port}{prefix}", flush=True)
    print("Az oldal csak ezen a számítógépen érhető el. Leállítás: Ctrl+C.\n", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        process = session["process"]
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
