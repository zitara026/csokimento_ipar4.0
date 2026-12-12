# Csokimentő – szimulált hűtőalagút

Oktatási célú projekt: a hőmérséklet, a termékek és a beavatkozás szimuláltak. Az MQTT-broker és a webes kezelőfelület csak a helyi gépen érhető el. Nem fizikai biztonsági rendszer.

## Telepítés és indítás Windows alatt

Telepíts Python 3.12-t, majd indítsd a `TELEPITES.cmd` fájlt. A csomagok telepítéséhez internetkapcsolat szükséges. Ezután indítsd a `HELYI_MEGTEKINTES.cmd` fájlt, és a konzolon megjelenő helyi címet nyisd meg böngészőben. A konzolablak maradjon nyitva. A 18883-as MQTT- és 8767-es webportnak szabadnak kell lennie.

## Ellenőrzés

`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`

Az ismételt összehasonlítás: `.\.venv\Scripts\python.exe tools\ismetelheto_kampany.py`. Az eredmény a `results` könyvtárban új egyedi mappába kerül. A csomagban szereplő korábbi eredmény és tesztnapló a `bizonyitek` mappában található.

A futtatás minden alkalommal új `results` mappákat hoz létre. A forrásfájlokban nincs létrehozott Git repository vagy távoli kapcsolat: ezt a beadás előtt külön repositoryba kell feltölteni. A dokumentáció a csomag felső szintjén található.
