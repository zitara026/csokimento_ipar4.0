"""Független brokerporton futó automatizált ellenőrzések és egyszeri A/B próba."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import uuid
from .experiment import DEFAULT, baseline_settings, save, validate


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class AutomatedTests:
    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.Lock()
        self.state = {"status": "idle", "kind": None, "result": None, "error": None}

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def start(self, kind, settings=None):
        if kind not in ("test_suite", "compare", "compare_scenario"):
            raise ValueError("Ismeretlen automatikus teszt")
        settings = validate(settings) if kind == "compare_scenario" else dict(DEFAULT)
        with self.lock:
            if self.state["status"] == "running":
                raise RuntimeError("Már fut egy automatikus ellenőrzés")
            self.state = {"status": "running", "kind": kind, "result": None, "error": None}
        threading.Thread(target=self._run, args=(kind, settings), daemon=True).start()

    def _run(self, kind, settings):
        folder = self.root / "results" / "automata" / uuid.uuid4().hex[:12]
        folder.mkdir(parents=True)
        try:
            config = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
            config["port"] = free_port()
            if kind != "compare_scenario":
                settings = baseline_settings(config)
            config_path = folder / "config.json"
            config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
            if kind == "test_suite":
                env = dict(os.environ, CSOKIMENTO_TEST_CONFIG=str(config_path), PYTHONUTF8="1")
                result = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-v"],
                                        cwd=self.root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
                output = result.stdout + result.stderr
                (folder / "tesztnaplo.txt").write_text(output, encoding="utf-8")
                if result.returncode:
                    raise RuntimeError("Az automatikus tesztek között sikertelen is van. Lásd a tesztnaplót: " + str(folder))
                report = {"message": "Az automatikus tesztek sikeresek.", "log": str(folder / "tesztnaplo.txt")}
            elif kind in ("compare", "compare_scenario"):
                results = []
                cases = [("baseline", baseline_settings(config))]
                if kind == "compare_scenario":
                    cases.append(("scenario", settings))
                total = len(cases) * 2
                for case, case_settings in cases:
                    control_path = folder / f"{case}.json"
                    save(control_path, case_settings)
                    for strategy in ("fixed", "feedback"):
                        with self.lock:
                            self.state["progress"] = {"current": len(results) + 1, "total": total, "case": case, "strategy": strategy}
                        command = [sys.executable, "-X", "utf8", "-m", "csokimento", "--strategy", strategy,
                                   "--duration", "2100", "--seed", "42", "--config", str(config_path),
                                   "--control-file", str(control_path)]
                        proc = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding="utf-8", timeout=120)
                        if proc.returncode:
                            raise RuntimeError("Az összehasonlító futás nem sikerült: " + proc.stderr[-1200:])
                        row = json.loads(proc.stdout.strip().splitlines()[-1])
                        if not row["completed"] or row["inside"] != 0 or not row["exits"]:
                            raise RuntimeError("A futás nem ért véget vagy maradt tétel az alagútban")
                        if type(row.get("command_timeouts")) is not int or row["command_timeouts"] != 0:
                            raise RuntimeError("Az összehasonlító futás parancsidőtúllépést tartalmaz, vagy ez nem ellenőrizhető; az eredmény nem hasonlítható össze megbízhatóan.")
                        outliers = sum(not 17 <= item["measured_c"] <= 21 for item in row["exits"])
                        results.append({"case": case, "strategy": strategy, "run_id": row["run_id"],
                                        "energy_kwh": row["energy_kwh"], "exited": row["exited"],
                                        "outside": outliers, "switches": row["switches"]})
                if len({row["exited"] for row in results}) != 1:
                    raise RuntimeError("Nem egyezik a futások kilépő tételszáma")
                report = {"message": "Azonos bemenettel és maggal végzett egyszeri összevetés; nem statisztikai kampány.",
                          "results": results, "settings": settings, "seed": 42, "duration_s": 2100}
            else:
                raise ValueError("Ismeretlen automatikus teszt")
            report.update(kind=kind, created_unix=time.time(), directory=str(folder))
            (folder / "eredmeny.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.lock:
                self.state.update(status="done", result=report)
        except Exception as error:
            (folder / "hiba.txt").write_text(str(error), encoding="utf-8")
            with self.lock:
                self.state.update(status="failed", error=str(error))
