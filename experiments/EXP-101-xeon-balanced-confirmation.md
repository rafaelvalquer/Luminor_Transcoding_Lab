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
