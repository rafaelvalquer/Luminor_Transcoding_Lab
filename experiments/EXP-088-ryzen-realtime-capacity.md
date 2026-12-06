# EXP-088 · Capacidade sustentável multicore no Ryzen

Os ganhos de throughput do EXP-078 e a composição do EXP-083 identificam candidatos para um teste com prazos. Cada par usa o mesmo corpus de voz, 20 ms por pacote, PCMA bidirecional, 200 chamadas por worker na referência de vazão e afinidade idêntica para ambos os braços. A campanha sob pacing usa cargas oferecidas explícitas.

Na triagem de capacidade, compare B1 e o candidato exato com 6.000, 7.000, 8.000, 9.000 e 10.000 chamadas. Faça três repetições alternadas de 120 s por carga, com 15 s de aquecimento. Comece com 16 workers em núcleos físicos. Execute separadamente as colocações SMT e automática, escolhendo CPUs explícitas quando houver exigência de distribuição por CCD. Registre CPU por worker, P99/P999, latência máxima, prazos e perdas.

Passe uma carga somente quando cada repetição entregar todos os pacotes sem violações e respeitar o limite de CPU em todos os workers. Submeta a maior carga aprovada a uma confirmação de 1.800 s. Sem carga aprovada, registre o menor ponto que falhou e o motivo observado.

Os ensaios usaram C4 (`pulse-pairs-indexed-target-decoder-pairs-native-lto`) e B1 Native+LTO, com colocação em 16 CPUs físicas e ptime de 20 ms. O snapshot de compilação `7c4bf45` passou na comparação de PCM, bitstream e estado. O runner da integração executa PCMA e PCMU em janelas separadas e consegue retomar a partir dos logs com `--resume` se manifesto e hashes coincidirem.

## Etapa PCMA

As 30 execuções completaram. Nenhuma das cinco cargas satisfez o critério de zero perda, zero atraso e até 85% de CPU por worker nos dois braços. As duas interrupções de entrega ocorreram em C4 com 6.000 chamadas (202 pacotes em uma repetição) e B1 com 9.000 (8.000 pacotes em uma repetição). Os 13 pares com entrega completa tiveram checksums iguais. A execução retomou 17 logs completos após a interrupção da sessão e manteve a ordem original dos pares.

| Chamadas | CPU média dos workers, mediana B1 → C4 | CPU do worker mais ocupado, mediana B1 → C4 | Pacotes atrasados nos três ensaios B1 / C4 |
|---:|---:|---:|---:|
| 6.000 | 56,22% → 52,83% | 60,83% → 57,46% | 1.858.570 / 1.314.752 |
| 7.000 | 63,66% → 61,75% | 69,17% → 65,81% | 4.967.200 / 3.933.488 |
| 8.000 | 72,52% → 69,03% | 77,45% → 74,41% | 10.528.528 / 4.582.252 |
| 9.000 | 78,75% → 75,53% | 82,95% → 78,46% | 2.162.056 / 344.000 |
| 10.000 | 87,32% → 84,71% | 89,18% → 86,87% | 2.740.932 / 6.794.748 |

O P99,9 variou entre 23,3 e 415,0 ms em B1 e 18,2 e 210,0 ms em C4. A latência de cauda e os atrasos variaram também entre rodadas da mesma carga. A triagem PCMA não disparou a confirmação de 30 minutos. [Manifesto e métricas dos 30 ensaios PCMA](evidence/exp-088-ryzen-pcma.zip)

## Etapa PCMU

As 30 execuções usaram a mesma voz, binários, afinidade, ordem dos pares e limites do PCMA. A maior retomada reutilizou 26 ensaios completos. Nenhuma carga obteve zero perda, zero atraso e até 85% de CPU por worker em todos os ensaios de qualquer braço. Os 10 pares com entrega completa tiveram checksums iguais.

| Chamadas | CPU média dos workers, mediana B1 → C4 | CPU do worker mais ocupado, mediana B1 → C4 | Pacotes atrasados B1 / C4 | Pacotes faltantes B1 / C4 |
|---:|---:|---:|---:|---:|
| 6.000 | 51,64% → 50,67% | 52,55% → 51,20% | 79.216 / 49.544 | 0 / 0 |
| 7.000 | 61,93% → 57,95% | 68,18% → 61,89% | 3.188.458 / 773.002 | 0 / 0 |
| 8.000 | 70,89% → 68,68% | 75,62% → 73,10% | 2.281.564 / 1.062.144 | 0 / 0 |
| 9.000 | 81,12% → 77,41% | 88,56% → 81,94% | 18.374.602 / 4.768.802 | 15.140 / 57.862 |
| 10.000 | 88,20% → 85,50% | 92,71% → 88,81% | 30.151.618 / 15.186.120 | 157.204 / 0 |

O P99,9 variou de 5,5 a 3.510,0 ms em B1 e de 4,5 a 1.490,0 ms em C4. A perda apareceu em cinco pares, com diferença entre braços e repetições. Em 6.000 chamadas, os dois braços ficaram abaixo do teto de CPU e entregaram todos os pacotes, mas tiveram violações de prazo. As três repetições impedem declarar capacidade sustentável ou disparar a confirmação de 30 minutos. O contraste de escalonamento do EXP-095 usa o mesmo executável para testar o deslocamento das fases em 6.000 chamadas. [Métricas dos 30 ensaios PCMU](evidence/exp-088-ryzen-pcmu.zip) · [EXP-095](EXP-095-worker-phase-offsets.md)
