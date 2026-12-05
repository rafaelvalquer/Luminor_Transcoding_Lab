# EXP-089 · Ocupação dos lotes do decoder com pacing

O teste de geometria confere 24 chamadas de decode a 20 ms com lote máximo 8. Com chegadas alinhadas há três grupos de oito por quadro. Com fases de 1 ms escalonadas há 16 grupos de uma lane e quatro de duas. O gate compara o histograma realizado com o previsto quando todos os pacotes chegam à saída e confere separadamente os casos com perdas.

A triagem usa B1, C2, C6 e o histórico persistente com G.729 congelado, mesma CPU, ptime de 10, 20 e 30 ms e largura máxima de 1, 2, 4 e 8. Rode o grupo `decoder-occupancy` com `--occupancy-traffic staggered` e compare com `aligned`. Em cada rodada, os braços de uma geometria são adjacentes e a ordem é invertida nas rodadas pares. Registre pistas por lote, fração de quadros SIMD, CPU, cauda, violações e faltas.

A composição síncrona mede o limite de preenchimento. O escalonamento de fases é determinístico e opera sem atrasar pacotes para completar lotes. Variação de intervalo entre pacotes, rajadas, abertura e encerramento de sessões precisam de tráfego próprio antes de extrapolar para RTP real.

## Triagem escalonada no Ryzen

O MinGW GCC Native+LTO passou no trace exato dos quatro braços e no teste de geometria alinhada e escalonada. A grade do runner `86ca1be` completou 144 ensaios de 3 s, com três repetições por combinação, 200 chamadas e afinidade fixa. O SHA-256 do G.729 congelado foi `371069af2073fa2c2dd1a2597bdad241fdf6905f87ed4278f911d955d43c328a`.

| Ptime e limite de lote | Grupos por fase | Fração de quadros com síntese AVX2 em lote |
|---|---|---:|
| 10 ms, lote 8 | 8 + 8 + 4 | 80% |
| 20 ms, lote 8 | 8 + 2 | 80% |
| 30 ms, lote 8 | 7 em vinte fases, 6 em dez | 0% |
| 10, 20 ou 30 ms, limite 1/2/4 | Grupos de até quatro canais | 0% |

O braço persistente reutilizou o histórico de todos os 6.000 lotes completos por repetição em 10 e 20 ms. Em 30 ms, usou síntese escalar e registrou zero reutilizações. O resíduo de C6 continua executando AVX2 dentro de cada chamada, inclusive nos grupos parciais. A campanha teve 2.506 pacotes atrasados em 15 execuções, sem faltas. Com limite 8 e ptime 10 ms, C6 registrou 220, 120 e 0 atrasos. A geometria de 30 ms oferece grupos de seis e sete para testar a hipótese do EXP-090. A janela curta mede ocupação e sensibilidade ao temporizador. A capacidade sustentável ainda exige confirmação sob carga. [Dados brutos](evidence/exp-089-paced-occupancy.zip)
