"""A szimuláció konfigurációjának indítás előtti ellenőrzése."""
import math


def validate_config(config):
    if not isinstance(config, dict):
        raise ValueError("A konfigurációnak JSON-objektumnak kell lennie")
    if config.get("host") != "127.0.0.1":
        raise ValueError("A broker kizárólag a 127.0.0.1 címen indulhat")

    def integer(name, minimum, maximum=None):
        value = config.get(name)
        if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
            raise ValueError(f"Érvénytelen konfigurációs érték: {name}")

    def number(name, minimum=None, maximum=None, positive=False):
        value = config.get(name)
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                or (minimum is not None and value < minimum) or (maximum is not None and value > maximum)
                or (positive and value <= 0)):
            raise ValueError(f"Érvénytelen konfigurációs érték: {name}")

    integer("port", 1, 65535)
    integer("residence_s", 1)
    integer("arrival_interval_s", 1)
    if type(config.get("seed")) is not int:
        raise ValueError("Érvénytelen konfigurációs érték: seed")
    for name in ("air_capacity_j_per_k", "product_capacity_j_per_k", "cop"):
        number(name, positive=True)
    for name in ("product_heat_transfer_w_per_k", "wall_transfer_w_per_k", "cooling_capacity_w",
                 "fan_w", "sensor_noise_sd_c", "exit_noise_sd_c"):
        number(name, minimum=0)
    for name in ("initial_air_c", "inlet_product_c"):
        number(name)
    number("ambient_c", minimum=15, maximum=40)
    number("fixed_cooling", minimum=0, maximum=1)
    return config
