"""Statisztikai A/B mérési kampány a mérnöki és gazdasági érték igazolására.

Összehasonlítja a rögzített (Fixed) és a visszacsatolt (Feedback) szabályozási stratégiát
több, azonos véletlen maggal indított párosított kísérletben, változó környezeti feltételek mellett.
"""
import json
import math
import random
from pathlib import Path
from .model import Tunnel
from .control import Controller
from .configuration import validate_config


def run_single_simulation(strategy, config, duration_s=1800, seed=42, ambient_c=22.0, sensor_bias_c=0.0, cooling_fault=False):
    validate_config(config)
    rng = random.Random(seed)
    tunnel = Tunnel(config)
    controller = Controller(strategy=strategy, fixed=config.get("fixed_cooling", 0.4))
    
    switches = 0
    previous_cooling = None
    exits = []
    
    arrival_interval = config.get("arrival_interval_s", 60)
    cooling_capacity = config["cooling_capacity_w"]
    cop = config["cop"]
    fan_w = config["fan_w"]
    
    for s in range(duration_s):
        # Tétel belépése
        if s < 1800 and s % arrival_interval == 0:
            tunnel.enter()
            
        # Virtuális érzékelő zajjal és esetleges eltolódással
        measured_air = tunnel.air_c + sensor_bias_c + rng.gauss(0, config["sensor_noise_sd_c"])
        
        # Vezérlői döntés
        cooling = controller.decide(measured_air, s)
        
        # Hibainjektálás: ha hűtőkiesés van, a tényleges hűtés 0
        actual_cooling = 0.0 if cooling_fault else cooling
        
        if previous_cooling is not None and actual_cooling != previous_cooling:
            switches += 1
        previous_cooling = actual_cooling
        
        # Fizikai folyamat léptetése
        exited_batches = tunnel.advance(actual_cooling, ambient_c)
        for b in exited_batches:
            exit_noise = rng.gauss(0, config.get("exit_noise_sd_c", 0.2))
            measured_exit = b.temperature_c + exit_noise
            exits.append({
                "id": b.id,
                "true_c": round(b.temperature_c, 3),
                "measured_c": round(measured_exit, 3),
                "in_band": 17.0 <= measured_exit <= 21.0
            })
            
    energy_kwh = tunnel.energy_j / 3_600_000.0
    outliers = sum(1 for e in exits if not e["in_band"])
    in_band_ratio = (len(exits) - outliers) / len(exits) * 100.0 if exits else None
    
    return {
        "strategy": strategy,
        "seed": seed,
        "ambient_c": ambient_c,
        "sensor_bias_c": sensor_bias_c,
        "cooling_fault": cooling_fault,
        "duration_s": duration_s,
        "entered": tunnel.entered,
        "exited": tunnel.exited,
        "energy_kwh": round(energy_kwh, 4),
        "specific_energy_kwh_per_kg": round(energy_kwh / tunnel.exited, 5) if tunnel.exited else None,
        "switches": switches,
        "outliers": outliers,
        "in_band_pct": round(in_band_ratio, 2) if in_band_ratio is not None else None,
        "mean_exit_c": round(sum(e["measured_c"] for e in exits) / len(exits), 2) if exits else None
    }


def run_campaign(config_path, num_pairs=10):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    
    scenarios = [
        {"name": "Névleges üzem (22°C)", "ambient_c": 22.0, "sensor_bias_c": 0.0, "cooling_fault": False},
        {"name": "Enyhe nyári terhelés (25°C)", "ambient_c": 25.0, "sensor_bias_c": 0.0, "cooling_fault": False},
        {"name": "Magas hőterhelés (28°C)", "ambient_c": 28.0, "sensor_bias_c": 0.0, "cooling_fault": False},
        {"name": "Extrém hőség (32°C)", "ambient_c": 32.0, "sensor_bias_c": 0.0, "cooling_fault": False},
        {"name": "Hűvös üzem (18°C)", "ambient_c": 18.0, "sensor_bias_c": 0.0, "cooling_fault": False},
        {"name": "Szenzor eltolódás (+1.0°C)", "ambient_c": 22.0, "sensor_bias_c": 1.0, "cooling_fault": False},
        {"name": "Szenzor eltolódás (-1.0°C)", "ambient_c": 22.0, "sensor_bias_c": -1.0, "cooling_fault": False},
        {"name": "Nyári kánikula + zaj (30°C)", "ambient_c": 30.0, "sensor_bias_c": 0.5, "cooling_fault": False},
        {"name": "Ingadozó környezet (26°C)", "ambient_c": 26.0, "sensor_bias_c": -0.5, "cooling_fault": False},
        {"name": "Időszakos hűtéskiesés", "ambient_c": 22.0, "sensor_bias_c": 0.0, "cooling_fault": True},
    ]
    
    pairs_to_run = scenarios[:num_pairs]
    results = []
    
    for i, sc in enumerate(pairs_to_run):
        seed = 100 + i * 37
        fixed_res = run_single_simulation(
            strategy="fixed", config=config, seed=seed,
            ambient_c=sc["ambient_c"], sensor_bias_c=sc["sensor_bias_c"], cooling_fault=sc["cooling_fault"]
        )
        feedback_res = run_single_simulation(
            strategy="feedback", config=config, seed=seed,
            ambient_c=sc["ambient_c"], sensor_bias_c=sc["sensor_bias_c"], cooling_fault=sc["cooling_fault"]
        )
        
        # Összehasonlító mutatók
        energy_saved_pct = ((fixed_res["energy_kwh"] - feedback_res["energy_kwh"]) / fixed_res["energy_kwh"]) * 100.0
        outlier_diff = fixed_res["outliers"] - feedback_res["outliers"]
        
        results.append({
            "scenario": sc["name"],
            "seed": seed,
            "ambient_c": sc["ambient_c"],
            "fixed": fixed_res,
            "feedback": feedback_res,
            "energy_saved_pct": round(energy_saved_pct, 2),
            "outlier_reduction": outlier_diff
        })
        
    # Összesített statisztika (a nem kieséses esetekre)
    valid_pairs = [r for r in results if not r["fixed"]["cooling_fault"]]
    avg_energy_fixed = sum(r["fixed"]["energy_kwh"] for r in valid_pairs) / len(valid_pairs)
    avg_energy_feedback = sum(r["feedback"]["energy_kwh"] for r in valid_pairs) / len(valid_pairs)
    overall_energy_saving_pct = ((avg_energy_fixed - avg_energy_feedback) / avg_energy_fixed) * 100.0
    
    total_outliers_fixed = sum(r["fixed"]["outliers"] for r in valid_pairs)
    total_outliers_feedback = sum(r["feedback"]["outliers"] for r in valid_pairs)
    
    summary = {
        "num_pairs": len(pairs_to_run),
        "avg_energy_fixed_kwh": round(avg_energy_fixed, 4),
        "avg_energy_feedback_kwh": round(avg_energy_feedback, 4),
        "overall_energy_saving_pct": round(overall_energy_saving_pct, 2),
        "total_outliers_fixed": total_outliers_fixed,
        "total_outliers_feedback": total_outliers_feedback,
        "pairs": results
    }
    return summary
