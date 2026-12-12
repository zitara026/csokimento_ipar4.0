"""Helyi MQTT-alkalmazási köridők elemzése, olvasási célra."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys


def analyze_run(run_dir):
    mqtt_file = Path(run_dir) / "mqtt.jsonl"
    if not mqtt_file.exists():
        return None
    samples = {}
    with mqtt_file.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            msg = json.loads(line)
            topic, payload = msg["topic"], msg["payload"]
            sid = payload.get("sample_id")
            if type(sid) is not int or sid < 0:
                continue
            part = next((name for suffix, name in (("/telemetry/air", "telemetry"),
                         ("/command/cooling", "command"), ("/state/cooling", "state")) if topic.endswith(suffix)), None)
            if part is not None:
                # QoS 1 ismétlés esetén az első megfigyelést használjuk.
                samples.setdefault(sid, {}).setdefault(part, (payload, msg.get("received_monotonic_ns")))

    timings, controller, actuator = [], [], []
    excluded = {"timeout": 0, "missing_message": 0, "missing_timestamp": 0, "invalid_timestamp": 0}
    for sid, parts in sorted(samples.items()):
        if "state" in parts and parts["state"][0].get("command_timeout") is True:
            excluded["timeout"] += 1
            continue
        if not all(name in parts for name in ("telemetry", "command", "state")):
            excluded["missing_message"] += 1
            continue
        telemetry, _ = parts["telemetry"]
        command, cmd_received = parts["command"]
        _, state_received = parts["state"]
        start = telemetry.get("sent_monotonic_ns")
        cmd_sent = command.get("sent_monotonic_ns")
        stamps = (start, cmd_sent, cmd_received, state_received)
        if any(value is None for value in stamps):
            excluded["missing_timestamp"] += 1
            continue
        if any(type(value) is not int or value < 0 for value in stamps) or not (start <= cmd_sent <= state_received and cmd_sent <= cmd_received):
            excluded["invalid_timestamp"] += 1
            continue
        timings.append((sid, (state_received - start) / 1_000_000))
        controller.append((cmd_received - start) / 1_000_000)
        actuator.append((state_received - cmd_sent) / 1_000_000)
    if not timings:
        return {"count": 0, "samples_seen": len(samples), "excluded": excluded}
    differences = [abs(b[1] - a[1]) for a, b in zip(timings, timings[1:]) if b[0] == a[0] + 1]
    ordered = sorted(value for _, value in timings)
    n = len(ordered)
    percentile = lambda p: ordered[max(0, math.ceil(p * n) - 1)]
    return {"count": n, "samples_seen": len(samples), "excluded": excluded,
            "mean_rtt_ms": round(statistics.mean(ordered), 2),
            "median_rtt_ms": round(statistics.median(ordered), 2),
            "p95_rtt_ms": round(percentile(0.95), 2), "p99_rtt_ms": round(percentile(0.99), 2),
            "max_rtt_ms": round(ordered[-1], 2), "min_rtt_ms": round(ordered[0], 2),
            "jitter_ms": round(statistics.mean(differences), 2) if differences else None,
            "jitter_pairs": len(differences),
            "mean_ctrl_delay_ms": round(statistics.mean(controller), 2),
            "mean_actuator_delay_ms": round(statistics.mean(actuator), 2)}


def main():
    parser = argparse.ArgumentParser(description="Helyi alkalmazási köridők elemzése, fájl módosítása nélkül.")
    parser.add_argument("folder", type=Path, help="A vizsgálandó futásmappa")
    args = parser.parse_args()
    try:
        result = analyze_run(args.folder)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"Az elemzés sikertelen: {exc}\n")
    if result is None:
        parser.exit(1, "A futás MQTT-naplója nem található.\n")
    print(json.dumps({"run_id": args.folder.name, **result}, indent=2, ensure_ascii=False))
    return 0 if result["count"] else 1


if __name__ == "__main__":
    sys.exit(main())
