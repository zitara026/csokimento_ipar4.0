"""Páros, ismételt szimulációk: leíró eredmények, nem valós üzemi mérés."""
import json
from pathlib import Path
import random
import statistics
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from csokimento.campaign import run_single_simulation


def bootstrap_mean_interval(values, seed=8675309, draws=5000):
    rng = random.Random(seed)
    means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(draws))
    return [means[int(0.025 * (draws - 1))], means[int(0.975 * (draws - 1))]]


def main():
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    rows = []
    for ambient in (18.0, 26.0, 32.0):
        for seed in range(1000, 1010):
            pair = {"ambient_c": ambient, "seed": seed}
            for mode in ("fixed", "feedback"):
                pair[mode] = run_single_simulation(mode, config, duration_s=1800, seed=seed, ambient_c=ambient)
            rows.append(pair)
    groups = []
    for ambient in (18.0, 26.0, 32.0):
        subset = [r for r in rows if r["ambient_c"] == ambient]
        energy = [r["feedback"]["energy_kwh"] - r["fixed"]["energy_kwh"] for r in subset]
        outside = [r["feedback"]["outliers"] - r["fixed"]["outliers"] for r in subset]
        groups.append({"ambient_c": ambient, "pairs": len(subset),
                       "mean_energy_delta_kwh": statistics.mean(energy),
                       "bootstrap_95_mean_energy_delta_kwh": bootstrap_mean_interval(energy),
                       "mean_outside_delta": statistics.mean(outside),
                       "bootstrap_95_mean_outside_delta": bootstrap_mean_interval(outside)})
    out = ROOT / "results" / ("ismetelheto_" + uuid.uuid4().hex[:12])
    out.mkdir(parents=True, exist_ok=False)
    result = {"model": "direct simulation; no MQTT", "duration_model_s": 1800,
              "interval": "percentile bootstrap, 5000 resamples within scenario; illustrative only",
              "config": config, "groups": groups, "pairs": rows}
    (out / "adatok.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# Ismételt páros szimuláció", "", "Az eltérés: visszacsatolt mínusz állandó. Tíz azonos maggal párosított futás környezeti hőmérsékletenként; a csoportok nem kerülnek összevonásra. A 95%-os intervallum 5000 bootstrap-újramintavételből származik, a tíz futásra és a zajmodellre feltételes. Szimulált energia és oktatási célsáv; nem üzemi mérés vagy selejtigazolás. Az adatút közvetlen modellhívás, nem MQTT-mérés.", "", "| Környezet | Párok | Átlag energiaeltérés (kWh) | 95% bootstrap | Átlagos sávon kívüli eltérés (db) | 95% bootstrap |", "|---|---:|---:|---|---:|---|"]
    for g in groups:
        a, b = g["bootstrap_95_mean_energy_delta_kwh"]
        c, d = g["bootstrap_95_mean_outside_delta"]
        lines.append(f"| {g['ambient_c']:.0f} °C | {g['pairs']} | {g['mean_energy_delta_kwh']:+.4f} | [{a:+.4f}; {b:+.4f}] | {g['mean_outside_delta']:+.2f} | [{c:+.2f}; {d:+.2f}] |")
    (out / "eredmenyek.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
