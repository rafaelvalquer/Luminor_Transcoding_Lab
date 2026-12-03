# Resultados medidos

O [relatório da v0.4](V04_RESULTS.md) registra a campanha prolongada de Pulse Pairs Fused no Xeon, as ablações do Fixed Codebook e a comparação no Ryzen.

## Pipeline e scheduler no Windows

Baseline no Ryzen 9 5950X com um worker físico, 200 chamadas configuradas, corpus sintético PCMA, ptime de 20 ms, medição de dois segundos e um segundo de aquecimento. Cada cenário teve três repetições. Os controles de codec puro mantêm um único estado ativo por sentido.

| Cenário de throughput | Mediana quadros/s | Mediana µs CPU/quadro |
|---|---:|---:|
| Codec puro | 143.698 | 6,804 |
| Codec e G.711 | 140.459 | 6,840 |
| Codec e organização por canal | 140.279 | 6,962 |
| Pipeline completo com diagnósticos desligados | 136.476 | 7,058 |
| Pipeline completo com checksum | 137.512 | 7,117 |
| Pipeline completo com telemetria | 134.343 | 7,182 |

O custo mediano pareado da telemetria foi de +1,59%. O custo mediano pareado do checksum foi de +0,18%. Os efeitos foram pequenos frente à variabilidade entre rodadas. Essa triagem usou a implementação inicial de corpus da v0.3, identificada pelo hash de build no manifesto. O corpus expandido foi depois separado do layout da entrada codificada para preservar o perfil de memória do pipeline completo.

| Cenário de tempo real | Wake P99 mediano | P99,9 fim a fim mediano | Atrasos nas três repetições |
|---|---:|---:|---:|
| Scheduler isolado, temporizador nativo | 1,0 ms | 3,2 ms | 0 |
| Scheduler isolado, temporizador nativo, 200 operações por quadro simulado | 1,6 ms | 4,6 ms | 0 |
| Scheduler isolado, sleep padrão | 18,0 ms | 25,3 ms | 1.320 |

O scheduler isolado com sleep perdeu prazos mesmo com o codec desligado. O temporizador do Windows afeta a latência observada nesse cenário. A capacidade sustentável ainda exige execução prolongada, carga progressiva e confirmação.

Dados em [summary.json](results/windows-amd-5950x/integrity-20261203T024134Z-d1003990/summary.json), [metrics.csv](results/windows-amd-5950x/integrity-20261203T024134Z-d1003990/metrics.csv) e [manifest.json](results/windows-amd-5950x/integrity-20261203T024134Z-d1003990/manifest.json). A [triagem multicore](MULTICORE_SCALABILITY_REPORT.md) usa a mesma plataforma e tem dados próprios.

Na triagem posterior do mesmo scheduler, com a build que separa o corpus pré-expandido, o P99 fim a fim mediano foi de 0,6 ms com timer nativo, 1,8 ms com híbrido de até 100 µs de spin e 14,8 ms com sleep padrão. O híbrido não mostrou benefício no cenário testado. [Dados dos três temporizadores](results/windows-amd-5950x/integrity-20261203T024859Z-1a5456b1/summary.json)

## Matriz de compilação no Windows

O pipeline em memória foi executado na direção de codificação, com 200 chamadas, um worker físico, PCMA sintético e três repetições de dois segundos. A coluna de CPU mostra medianas descritivas.

| Build | Mediana quadros/s | Mediana µs CPU/quadro |
|---|---:|---:|
| B0 baseline O3 | 87.310 | 11,364 |
| Baseline Native | 91.985 | 10,848 |
| Baseline Native+LTO | 91.023 | 10,815 |
| Scalar dinâmico | 86.486 | 11,563 |
| Scalar estático O3 | 87.511 | 11,427 |
| Combined dinâmico | 86.087 | 11,494 |
| Combined estático O3 | 88.632 | 11,213 |
| Combined Native+LTO | 90.312 | 11,073 |

Native+LTO do baseline reduziu a CPU por quadro em 5,05% na mediana pareada frente ao B0. O Combined Native+LTO ainda custou 2,39% a mais por quadro frente ao baseline Native+LTO. A comparação é local ao Ryzen. [Dados da matriz](results/windows-amd-5950x/compiler-20261203T024710Z-c128843f/summary.json)

A ablação Phi Hoist foi bit-exact e teve economia mediana pareada de 0,57% em dez repetições. O intervalo bootstrap exploratório de 95% foi de −0,91% a +1,69%, deixando o efeito inconclusivo. [EXP-039](experiments/EXP-039.md)

### Confirmação em dez repetições

| Build | Mediana quadros/s | Mediana µs CPU/quadro |
|---|---:|---:|
| B0 baseline O3 | 87.699 | 11,389 |
| Baseline Native+LTO | 93.307 | 10,734 |
| Combined Native+LTO | 90.291 | 11,040 |

O baseline Native+LTO economizou 5,66% de CPU por quadro frente ao B0. O intervalo bootstrap exploratório de 95% foi de 5,19% a 7,06%. O Combined Native+LTO economizou 3,00% frente ao B0 e custou 3,89% a mais que o baseline Native+LTO na comparação pareada. O intervalo exploratório para esse acréscimo foi de 1,98% a 4,50%. Entre as builds submetidas à confirmação no Ryzen, a referência mais eficiente foi o baseline Native+LTO. [Resultados dos dez pares](results/windows-amd-5950x/compiler-20261203T025114Z-de050311/summary.json)
