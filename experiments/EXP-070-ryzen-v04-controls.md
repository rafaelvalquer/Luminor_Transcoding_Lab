# EXP-070 · Consolidação dos controles v0.4 no Ryzen Windows

**Hipótese** — Indexed Target reduz CPU frente ao melhor bcg729 compilado no Ryzen quando as flags são comuns. A triagem também compara os controles O3 e LTO portátil.

**Método** — Ryzen 9 5950X, MinGW GCC 16.2, PCMA, 200 chamadas, um worker físico e o WAV LibriSpeech de fingerprint `28edc477244318f0`. Dez rodadas com seis braços em ordem invertida nas rodadas pares. Cada execução mediu 6 s após 2 s de aquecimento. Os dois sentidos foram medidos em séries próprias. Todas as builds O3, LTO e Native+LTO selecionadas passaram no trace diferencial. Registros locais em `results/windows-amd-5950x/v06-consolidation/`.

| Build | Encode (µs/quadro) | Bidirecional (µs/quadro) |
|---|---:|---:|
| bcg729 O3, B0 | 11,612 | 7,139 |
| bcg729 LTO portátil | 11,679 | 7,118 |
| bcg729 Native+LTO, B1 nesta grade | 10,919 | 6,741 |
| Pulse Pairs Fused LTO portátil | 11,173 | 6,899 |
| Indexed Target LTO portátil | 10,922 | 6,884 |
| Indexed Target Native+LTO | 10,695 | 6,549 |

Com LTO portátil nos dois braços, Indexed Target economizou 6,01% [5,80%, 6,81%] em encode e 4,55% [1,24%, 5,69%] em bidirecional. Com Native+LTO nos dois braços, economizou 2,06% [0,76%, 4,15%] e 2,45% [2,34%, 4,98%], respectivamente. O throughput pareado neste último caso cresceu 1,47% e 2,82%. Todos os intervalos são bootstrap pareados de 95%.

**Decisão** — A vantagem de Indexed Target reapareceu com flags iguais. Neste host e nesta grade, Native+LTO foi o melhor bcg729 e reduziu a margem em relação ao contraste com LTO portátil. O teste é uma reprodução curta de triagem. A promoção exige confirmação no protocolo de 120 s e capacidade sustentável. [JSON e CSV originais](evidence/exp-070-ryzen.zip)
