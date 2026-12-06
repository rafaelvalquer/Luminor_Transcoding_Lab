# EXP-101 · Confirmação balanceada no Xeon

No EXP-094, o novo pós-filtro com Fused economizou 1,97% de CPU no bidirecional frente a C7. A economia estimada frente a B1 variou de 9,03% quando o controle iniciou a rodada a 22,25% quando encerrou. A confirmação preserva os hashes e separa a influência da ordem no contraste. [EXP-094](EXP-094-partial-postfilter-synthesis.md)

O runner oferece `--trial-order balanced` para contrastes do compilador. Em três braços, um ciclo de seis rodadas coloca cada braço duas vezes em cada posição e usa duas vezes cada par direcionado de vizinhos. O manifesto registra a ordem inicial e os parâmetros que geram a sequência. As marcas de tempo nos registros mostram a ordem executada. Uma retomada usa a mesma semente, a mesma seleção de braços e a numeração original com `--start-repetition`.

Use os executáveis LTO portátil de B1, C7 e Fused com curto prazo parcial do EXP-094. Meça dois ciclos completos, 120 s por braço após 15 s de aquecimento, ptime de 20 ms, 200 chamadas PCMA bidirecionais, a mesma voz e o mesmo G.729 congelado, com um worker na CPU lógica 0. Compare a mediana pareada e o intervalo de confiança frente a cada controle. Registre a variação por ordem e use `--capture-linux-counters` para conferir steal e throttling no intervalo de cada ensaio. A validação de prazos segue separada.

Exporte as 12 rodadas com os diretórios de cada segmento do runner. O ZIP preserva os valores por ensaio, os hashes, a ordem, a afinidade e os contadores de escalonamento sem os nomes de cgroups nem os caminhos de entrada.

```sh
python tools/archive_research_evidence.py DIRETORIO_DO_RUN \
  --case baseline-lto-control \
  --case pulse-pairs-fused-decoder-pairs-residual-lto \
  --case pulse-pairs-fused-decoder-short-term-partial-residual-lto \
  --expected-rounds 12 --output exp-101-xeon.zip
```

## Confirmação com 12 rodadas

Foram concluídos 36 ensaios bidirecionais no Xeon Platinum 8259CL. Os executáveis LTO portátil do EXP-094 foram preservados, com fonte `708107c` e controlador `1103a87`. As retomadas repetiram integralmente as rodadas 7 e 12. As três versões compartilharam o mesmo fingerprint do corpus nos 36 ensaios. Cada braço ocupou quatro vezes cada posição, e cada par direcionado de vizinhos ocorreu quatro vezes.

| Braço | CPU por quadro, mediana | Quadros/s, mediana |
|---|---:|---:|
| B1 bcg729 LTO portátil | 12,322 µs | 81.138 |
| C7 Fused com síntese em pares e resíduo | 11,466 µs | 87.201 |
| Fused com síntese de curto prazo em lotes parciais | 11,256 µs | 88.828 |

| Contraste | Economia pareada de CPU, mediana | Intervalo bootstrap exploratório de 95% |
|---|---:|---:|
| C7 frente a B1 | 6,95% | 6,56%–7,27% |
| Curto prazo parcial frente a B1 | 8,67% | 8,30%–9,17% |
| Curto prazo parcial frente a C7 | 1,92% | 1,61%–2,23% |

A estimativa por posição do controle, com quatro rodadas por posição, variou de 8,43% a 8,78% frente a B1 e de 1,75% a 2,02% frente a C7. A amplitude por posição frente a B1 foi menor que a observada no EXP-094. O steal na CPU 0 variou de 0,25% a 1,47% e os cgroups observados registraram zero períodos de throttling. O throughput processou quantidades diferentes de quadros por braço. A equivalência de PCM, bitstream e estado se apoia no gate diferencial do EXP-094. O candidato confirma economia bidirecional nesse protocolo e segue em avaliação sob pacing. [Métricas, hashes e ordem dos 36 ensaios](evidence/exp-101-xeon.zip)
