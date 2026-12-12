"""Elmentett szimulációs futás állományainak olvasásos konzisztenciaellenőrzése."""
import argparse
import json
from pathlib import Path
import sys


def audit_run(folder):
    folder = Path(folder)
    errors, warnings = [], []
    try:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        if not isinstance(summary, dict) or not isinstance(config, dict):
            raise ValueError("az összegzés és a konfiguráció objektum legyen")
        duration = summary["duration_s"]
        if type(duration) is not int or not 0 <= duration <= 86400:
            raise ValueError("érvénytelen duration_s")
        run_id = summary["run_id"]
        if not isinstance(run_id, str) or folder.name != run_id:
            raise ValueError("a futásazonosító és a mappa neve eltér")
        if summary.get("completed") is not True:
            errors.append("A futás összegzése szerint nem fejeződött be.")
        refs = []
        for line in (folder / "reference.jsonl").read_text(encoding="utf-8").splitlines():
            refs.append(json.loads(line)["sim_time_s"])
        if refs != list(range(duration)):
            errors.append("A referenciaállapot-sorok hiányosak, ismétlődnek vagy sorrendjük hibás.")
        observed = {"telemetry/air": set(), "state/cooling": set()}
        timeout_samples = set()
        end_seen = False
        for line in (folder / "mqtt.jsonl").read_text(encoding="utf-8").splitlines():
            msg = json.loads(line)
            topic, payload = msg["topic"], msg["payload"]
            if not isinstance(topic, str) or not isinstance(payload, dict) or payload.get("run_id") != run_id:
                errors.append("A naplóban hibás vagy más futáshoz tartozó üzenet található.")
                continue
            for suffix in observed:
                if topic.endswith("/" + suffix):
                    sample = payload.get("sample_id")
                    if type(sample) is not int or not 0 <= sample < duration:
                        errors.append(f"Érvénytelen mintaazonosító: {suffix}.")
                        continue
                    observed[suffix].add(sample)
                    if suffix == "state/cooling" and payload.get("command_timeout") is True:
                        timeout_samples.add(sample)
            if topic.endswith("/events/run") and payload.get("event") == "end" and payload.get("sim_time_s") == duration:
                end_seen = True
        for suffix, samples in observed.items():
            missing = set(range(duration)) - samples
            if missing:
                errors.append(f"Hiányzó {suffix} minták száma: {len(missing)}.")
        if not end_seen:
            errors.append("A várt záróesemény nem található a naplóban.")
        timeouts = summary.get("command_timeouts")
        if type(timeouts) is not int:
            warnings.append("Az összegzésben nincs ellenőrizhető időtúllépésszám; a futás lehet régebbi verziójú.")
        elif timeouts != len(timeout_samples):
            errors.append("Az időtúllépések száma eltér az összegzésben és az állapotüzenetekben.")
        elif timeouts:
            warnings.append(f"A futásban {timeouts} parancsidőtúllépés volt; az eredményt ennek ismeretében kell értelmezni.")
        return {"run_id": run_id, "duration_s": duration, "ok": not errors, "errors": errors, "warnings": warnings}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"run_id": folder.name, "ok": False, "errors": [f"Az eredmény nem olvasható vagy hiányos: {exc}"], "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description="Korábbi futás naplóinak ellenőrzése; nem módosít fájlokat.")
    parser.add_argument("folder", type=Path, help="A results alatti futásmappa")
    result = audit_run(parser.parse_args().folder)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
