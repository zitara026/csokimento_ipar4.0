"""Gyorsított, léptetett prototípus; ez nem valós idejű hibateszt."""
import argparse
import json
import math
from pathlib import Path
import queue
import random
import threading
import time
import uuid

from .control import Controller
from .messaging import Client, LocalBroker
from .model import Tunnel
from .monitor import ActuatorMonitor
from .experiment import DEFAULT, load
from .configuration import validate_config


def main():
    parser = argparse.ArgumentParser(description="Csokimentő: MQTT-s, léptetett hűtőalagút")
    parser.add_argument("--strategy", choices=("fixed", "feedback"), default="feedback")
    parser.add_argument("--duration", type=int, default=360, help="Futás hossza modellmásodpercben")
    parser.add_argument("--seed", type=int, help="Az érzékelőzaj magja")
    parser.add_argument("--delay", type=float, default=0, help="Várakozás lépésenként, valódi másodpercben")
    parser.add_argument("--run-id", help=argparse.SUPPRESS)
    parser.add_argument("--control-file", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--command-timeout", type=float, default=2.0, help="Parancsvárakozás valódi másodpercben")
    parser.add_argument("--drop-commands", help="Szimulált parancskiesés: első:utolsó minta, mindkét határ beleértve")
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parent.parent / "config.json")
    args = parser.parse_args()
    if args.duration < 1 or args.duration > 86400:
        parser.error("A futás időtartama 1 és 86400 másodperc között lehet")
    if not math.isfinite(args.delay) or not 0 <= args.delay <= 5:
        parser.error("A lépésenkénti várakozás 0 és 5 másodperc között lehet")
    if not math.isfinite(args.command_timeout) or not 0.05 <= args.command_timeout <= 30:
        parser.error("A parancsidőtúllépés 0,05 és 30 másodperc között lehet")
    drop_range = None
    if args.drop_commands:
        try:
            first, last = map(int, args.drop_commands.split(":"))
            if first < 0 or first > last or last >= args.duration:
                raise ValueError()
            drop_range = (first, last)
        except ValueError:
            parser.error("A kiesés formátuma első:utolsó, a futás mintáin belül")
    try:
        config = validate_config(json.loads(args.config.read_text(encoding="utf-8")))
    except (ValueError, OSError) as exc:
        parser.error(f"A konfiguráció nem használható: {exc}")
    seed = args.seed if args.seed is not None else config["seed"]
    rng = random.Random(seed)
    run_id = args.run_id or uuid.uuid4().hex[:12]
    if len(run_id) != 12 or any(c not in '0123456789abcdef' for c in run_id):
        parser.error("Érvénytelen futásazonosító")
    base = f"zita/choco/{run_id}"
    out = Path(__file__).resolve().parent.parent / "results" / run_id
    out.mkdir(parents=True, exist_ok=True)
    # A webes indító előzetesen manual.json-t hozhat létre, de korábbi
    # futásnaplót vagy összegzést soha nem szabad felülírni.
    reserved = ("config.json", "mqtt.jsonl", "reference.jsonl", "summary.json")
    if any((out / name).exists() for name in reserved):
        raise FileExistsError(f"A futásazonosítóhoz már létezik eredmény: {run_id}")
    with (out / "config.json").open("x", encoding="utf-8") as config_file:
        json.dump(config, config_file, indent=2, ensure_ascii=False)
    commands = queue.Queue()
    final_ack = threading.Event()
    last_seen = -1
    controller = Controller(args.strategy, config["fixed_cooling"])
    tunnel = Tunnel(config)
    monitor = ActuatorMonitor()
    clients = []
    broker = LocalBroker(config["host"], config["port"])
    completed = False
    switches = 0
    previous_cooling = None
    exits = []
    timeout_active = False
    timeout_count = 0
    experiment = {**DEFAULT, "ambient_c": config["ambient_c"]}
    with (out / "mqtt.jsonl").open("x", encoding="utf-8") as log, (out / "reference.jsonl").open("x", encoding="utf-8") as ref:
        def observed(topic, payload):
            log.write(json.dumps({"received_monotonic_ns": time.monotonic_ns(), "topic": topic, "payload": payload}, allow_nan=False) + "\n")
            log.flush()
            if topic.endswith("/events/run") and payload.get("event") == "end":
                final_ack.set()

        controller_client = None

        def on_measurement(topic, payload):
            nonlocal last_seen
            sample = payload["sample_id"]
            temp = float(payload["temperature_c"])
            if payload.get("run_id") != run_id or type(sample) is not int or sample <= last_seen or not math.isfinite(temp):
                return
            decision = controller.decide(temp, payload["sim_time_s"])
            last_seen = sample
            if drop_range and drop_range[0] <= sample <= drop_range[1]:
                return  # Teszthez szándékosan elhagyott parancs.
            controller_client.publish(base + "/command/cooling", {"run_id": run_id, "sample_id": sample,
                                      "sim_time_s": payload["sim_time_s"], "cooling": decision,
                                      "sent_monotonic_ns": time.monotonic_ns()})

        def on_command(topic, payload):
            if isinstance(payload, dict):
                commands.put(payload)

        try:
            broker.start()
            logger = Client("logger-" + run_id, config["host"], config["port"], base + "/#", observed)
            clients.append(logger)
            controller_client = Client("controller-" + run_id, config["host"], config["port"],
                                       base + "/telemetry/air", on_measurement)
            clients.append(controller_client)
            plant = Client("plant-" + run_id, config["host"], config["port"], base + "/command/cooling", on_command)
            clients.append(plant)
            for sample in range(args.duration):
                new_experiment = load(args.control_file) if args.control_file else experiment
                if new_experiment != experiment:
                    experiment = new_experiment
                    plant.publish(base + "/events/experiment", {"run_id": run_id, "sim_time_s": sample,
                                  "settings": experiment, "event": "settings_changed"})
                if sample < 1800 and sample % config["arrival_interval_s"] == 0:
                    batch = tunnel.enter()
                    plant.publish(base + "/events/batch", {"run_id": run_id, "event": "enter", "id": batch.id,
                                  "sim_time_s": sample, "mass_kg": 1.0, "temperature_c": batch.temperature_c})
                measured = tunnel.air_c + experiment["sensor_bias_c"] + rng.gauss(0, config["sensor_noise_sd_c"])
                plant.publish(base + "/telemetry/air", {"run_id": run_id, "sample_id": sample, "sim_time_s": sample,
                              "temperature_c": measured, "unit": "C", "sent_monotonic_ns": time.monotonic_ns()})
                deadline = time.monotonic() + args.command_timeout
                cooling = None
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    try:
                        command = commands.get(timeout=remaining)
                    except queue.Empty:
                        break
                    if command.get("run_id") == run_id and type(command.get("sample_id")) is int and command.get("sample_id") == sample:
                        try:
                            if isinstance(command["cooling"], bool):
                                continue
                            candidate = float(command["cooling"])
                        except (KeyError, ValueError, TypeError):
                            continue
                        if math.isfinite(candidate) and 0 <= candidate <= 1:
                            cooling = candidate
                            break
                timed_out = cooling is None
                if timed_out:
                    timeout_count += 1
                    cooling = 0.0  # Szimulációs alapállapot, nem igazolt ipari fail-safe.
                if timed_out != timeout_active:
                    timeout_active = timed_out
                    plant.publish(base + "/events/alert", {"run_id": run_id, "sim_time_s": sample,
                                  "type": "command_timeout", "state": "active" if timed_out else "cleared",
                                  "timeout_s": args.command_timeout, "fallback_cooling": 0.0})
                requested_cooling = None if timed_out else cooling
                cooling = 0.0 if experiment["cooling_fault"] else cooling
                if timed_out:
                    monitor.missing_command()
                    alarm = None
                else:
                    alarm = monitor.update(requested_cooling, cooling)
                if alarm:
                    plant.publish(base + "/events/alert", {"run_id": run_id, "sim_time_s": sample,
                                  "type": "actuator_mismatch", "state": alarm,
                                  "requested_cooling": requested_cooling, "applied_cooling": cooling,
                                  "source": "simulated_actuator_feedback"})
                if previous_cooling is not None and cooling != previous_cooling:
                    switches += 1
                previous_cooling = cooling
                state = {"run_id": run_id, "sample_id": sample, "sim_time_s": sample, "cooling": cooling,
                         "requested_cooling": requested_cooling, "cooling_fault": experiment["cooling_fault"],
                         "command_timeout": timed_out,
                         "sent_monotonic_ns": time.monotonic_ns()}
                plant.publish(base + "/state/cooling", state)
                ref.write(json.dumps({"sim_time_s": sample, "air_true_c": tunnel.air_c, "experiment": experiment,
                                     "batches": [{"id": b.id, "temperature_c": b.temperature_c} for b in tunnel.batches]}) + "\n")
                for batch in tunnel.advance(cooling, experiment["ambient_c"]):
                    measured_exit = batch.temperature_c + rng.gauss(0, config["exit_noise_sd_c"])
                    exits.append({"id": batch.id, "true_c": batch.temperature_c, "measured_c": measured_exit})
                    plant.publish(base + "/events/batch", {"run_id": run_id, "event": "exit", "id": batch.id,
                                  "sim_time_s": tunnel.time_s, "mass_kg": 1.0, "temperature_c": measured_exit})
                if args.delay:
                    time.sleep(args.delay)
            plant.publish(base + "/events/run", {"run_id": run_id, "event": "end", "sim_time_s": tunnel.time_s})
            if not final_ack.wait(3):
                raise TimeoutError("A futás záróeseménye nem került a naplóba")
            completed = True
        finally:
            for client in reversed(clients):
                client.close()
            broker.close()
            summary = {"run_id": run_id, "completed": completed, "mode": "accelerated_lockstep",
                       "strategy": args.strategy, "seed": seed, "duration_s": tunnel.time_s,
                       "entered": tunnel.entered, "exited": tunnel.exited, "inside": len(tunnel.batches),
                       "energy_kwh": tunnel.energy_j / 3_600_000, "switches": switches, "exits": exits,
                       "command_timeouts": timeout_count, "command_timeout_s": args.command_timeout,
                       "injected_drop_range": drop_range,
                       "note": "Oktatási modell; nem valós idejű vagy élelmiszer-minőségi mérés."}
            with (out / "summary.json").open("x", encoding="utf-8") as summary_file:
                json.dump(summary, summary_file, indent=2, ensure_ascii=False)
    print(json.dumps({"result_directory": str(out), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
