"""A helyi kezelő által állítható, szimulált kísérleti zavarok."""
import json
import math
import os
from pathlib import Path
import uuid

DEFAULT = {"ambient_c": 26, "sensor_bias_c": 0, "cooling_fault": False}


def baseline_settings(config):
    """A környezet alapértéke az adott futás konfigurációjából származik."""
    return validate({**DEFAULT, "ambient_c": config["ambient_c"]})


def validate(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULT):
        raise ValueError("Érvénytelen tesztbeállítás")
    for key, low, high in (("ambient_c", 15, 40), ("sensor_bias_c", -5, 5)):
        number = value[key]
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number) or not low <= number <= high:
            raise ValueError(f"Érvénytelen tesztparaméter: {key} ({low}–{high})")
    if type(value["cooling_fault"]) is not bool:
        raise ValueError("Érvénytelen hűtőhiba")
    return dict(value)


def save(path, value):
    path = Path(path)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(validate(value)), encoding="utf-8")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def load(path):
    if path is None or not path.exists():
        return dict(DEFAULT)
    return validate(json.loads(path.read_text(encoding="utf-8")))
