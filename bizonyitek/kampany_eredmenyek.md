# Ismételt páros szimuláció

Az eltérés: visszacsatolt mínusz állandó. Tíz azonos maggal párosított futás környezeti hőmérsékletenként; a csoportok nem kerülnek összevonásra. A 95%-os intervallum 5000 bootstrap-újramintavételből származik, a tíz futásra és a zajmodellre feltételes. Szimulált energia és oktatási célsáv; nem üzemi mérés vagy selejtigazolás. Az adatút közvetlen modellhívás, nem MQTT-mérés.

| Környezet | Párok | Átlag energiaeltérés (kWh) | 95% bootstrap | Átlagos sávon kívüli eltérés (db) | 95% bootstrap |
|---|---:|---:|---|---:|---|
| 18 °C | 10 | -0.0071 | [-0.0073; -0.0069] | -0.10 | [-0.30; +0.00] |
| 26 °C | 10 | +0.0289 | [+0.0286; +0.0292] | +0.00 | [+0.00; +0.00] |
| 32 °C | 10 | +0.0564 | [+0.0561; +0.0567] | -13.00 | [-13.40; -12.60] |
