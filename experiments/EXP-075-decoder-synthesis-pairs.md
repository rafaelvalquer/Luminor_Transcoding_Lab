# EXP-075 · Síntese LPC AVX2 com pares de taps

O kernel agrupa os dez coeficientes em cinco pares de palavras de 16 bits e guarda pares adjacentes de amostras reconstruídas. Cada posição de 32 bits representa dois taps da mesma chamada. `VPMADDWD` soma os dois produtos por chamada sem atravessar lanes. A soma do filtro e o arredondamento são módulo 2³². O caso extremo de dois produtos `INT16_MIN × INT16_MIN` produz `INT32_MIN` módulo 2³², como no oráculo. A ordem dos subquadros e a saturação final de PCM16 permanecem iguais.

No Ryzen 5950X, GCC 16.2, CPU lógica 0, dez pares de 50.000 subquadros, a mediana de aceleração pareada foi **1,45×** frente ao AVX2 anterior, ambos com transposição de entrada e saída. O oráculo passou em 20.000 inicializações e 4.000 subquadros contínuos, incluindo o caso limite dirigido. O microkernel passou em Clang com ASan e UBSan estritos.

## Caminho inteiro no Ryzen Windows

As três builds usaram Native+LTO. Foram dez rodadas alternadas de 5 s medidos e 2 s de aquecimento com um worker físico, PCMA, 200 chamadas e o corpus inglês `28edc477244318f0`. As duas variantes em lote executaram apenas lotes completos neste throughput.

| Direção | bcg729 Native+LTO | Lote AVX2 original | Lote AVX2 em pares | Economia em pares vs bcg729 (IC95%) | Throughput em pares vs bcg729 |
|---|---:|---:|---:|---:|---:|
| Decode | 2,317 µs | 2,186 µs | 2,118 µs | 8,70% [6,89%, 10,35%] | +9,53% |
| Bidirecional | 6,495 µs | 6,450 µs | 6,469 µs | 1,21% [−1,27%, 3,19%] | +0,79% |

O contraste entre as duas variantes em lote mostrou 3,10% [1,21%, 4,99%] de economia no decoder e 0,50% [−0,52%, 1,31%] no bidirecional. As três builds passaram nos 21.504 quadros de trace. Nos dois braços AVX2, o verificador observou 1.625 lotes de oito lanes e concordância de estados em todos os quadros. O novo kernel também reproduziu o bcg729 nos 17.536 vetores Annex A e 28.625 quadros de voz em inglês e português. [Novos trechos de voz inglesa](../datasets/librispeech-v06-additions.json)

**Decisão** — Os pares de taps são promissores para decodificação com lotes cheios. O efeito bidirecional está inconclusivo. A variante fica opt-in. Os ensaios medem a implementação com transposição por subquadro. Ainda falta medir estado SoA persistente e cobertura efetiva sob pacing. [Resultados, validação e manifestos](evidence/exp-075-decoder-pairs.zip)
