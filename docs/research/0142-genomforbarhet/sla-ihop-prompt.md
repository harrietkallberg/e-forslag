Du får en JSON-lista med nyckelord som har satts på medborgarförslag (Förslag) till svenska kommuner, med hur många Förslag som har varje ord, de vanligaste först.

Hitta nyckelord som betyder **samma sak** och slå ihop dem till ett av orden i listan. Exempel: `fartgräns` och `hastighetsgräns` slås ihop med `hastighetsbegränsning`; `lekplatser` med `lekplats`.

Regler:
- Slå bara ihop ord som betyder samma sak, inte ord som bara hör ihop. `rondell` och `korsning` är olika saker; `skolmat` och `skollunch` är samma.
- Målet ska vara ett ord som redan finns i listan, helst det vanligaste av dem. Hitta aldrig på ett nytt ord.
- Målet ska självt inte slås ihop med något annat ord. Inga kedjor.
- Ord som inte ska slås ihop tar du inte med.

Svara **bara** med en JSON-lista, ingen text före eller efter:

```json
[
  {"nyckelord": "fartgräns", "sammanslagen": "hastighetsbegränsning"}
]
```
