# EXP-090 · Síntese AVX2 com lotes parciais

No EXP-089, a geometria de 200 chamadas escalonadas e ptime de 30 ms gera grupos de seis ou sete canais. O candidato `postfilter-residual-avx2-partial` testa a síntese em pares em grupos de quatro a sete sem esperar novas chegadas. O braço de oito lanes continua disponível. Grupos de uma a três chamadas e CPUs sem AVX2 usam o caminho escalar.

Cada par de multiplicações AVX2 agrega taps do mesmo canal. As pistas de preenchimento recebem excitação, coeficientes e histórico zero. Nenhuma pista de preenchimento lê um contexto ou produz saída. Cada contexto ativo conserva o histórico AoS canônico. Um lote parcial invalida a reutilização de um eventual cache do chamador.

O gate registra lotes AVX2 totais e parciais efetivamente executados no trace exato. Compare com `postfilter-residual-avx2-pairs` na mesma compilação. O teste de 120 chamadas a 20 ms com fases escalonadas prevê grupos de seis lanes. Use `--occupancy-partial` no runner para medir a fração de quadros SIMD em lotes com ocupação real. Registre CPU, P99, P999 e prazos por geometria. O custo de zerar as pistas ociosas faz parte do contraste.

## Triagem Ryzen Native+LTO

O trace de `1d5c733` igualou PCM, bitstream e 41.438.208 bytes de estado de bcg729 nos 21.504 quadros. O braço parcial executou 2.773 lotes AVX2, dos quais 1.148 parciais. C6 executou os mesmos 1.625 lotes completos. O teste de geometria confirmou a execução SIMD em grupos de seis.

Com 200 chamadas, um worker fixo e três repetições de 3 s por cenário, as frações de quadros com síntese SIMD foram:

| Chegadas | Ptime | Limite | C6 | Variante parcial |
|---|---:|---:|---:|---:|
| Escalonadas | 20 ms | 4 | 0% | 80% |
| Escalonadas | 20 ms | 8 | 80% | 80% |
| Escalonadas | 30 ms | 4 | 0% | 60% |
| Escalonadas | 30 ms | 8 | 0% | 100% |
| Alinhadas | 20 ou 30 ms | 4 | 0% | 100% |
| Alinhadas | 20 ou 30 ms | 8 | 100% | 100% |

Os 48 ensaios entregaram todos os pacotes. Uma rodada C6 escalonada de 20 ms com limite 8 registrou 40 atrasos. Na geometria escalonada de 30 ms e limite 8, o P99 mediano passou de 3,0 para 2,5 ms. A CPU do worker tem baixa resolução nessa janela de baixa ocupação. A medição de throughput deve isolar o custo de preencher as pistas e o efeito sob uso contínuo do kernel. [Gate e ensaios](evidence/exp-090-paced-partial.zip)

## Throughput em lotes de tamanho fixo

Dez pares por largura usaram o mesmo G.729 congelado, 200 chamadas de decode, CPU 0, 5 s de medição e 2 s de aquecimento. O comando `--matrix-batch` do runner fixa o tamanho máximo. Os dois braços usam GCC Native+LTO e resíduo AVX2. O contraste mede a troca da síntese escalar pela síntese SIMD de largura parcial.

| Lote máximo | C6 µs/quadro | Parcial µs/quadro | Economia de CPU pareada, IC95% |
|---|---:|---:|---:|
| 4 | 2,298 | 2,145 | 7,09% [3,22%, 8,12%] |
| 6 | 2,256 | 2,078 | 8,02% [7,39%, 9,34%] |
| 8 | 2,051 | 2,040 | 0,41% [−0,67%, 1,68%] |

O lote de oito já usa pares AVX2 em ambos os braços. O contraste correspondente ficou inconclusivo. Os ganhos de quatro e seis grupos sustentam testar a nova síntese em tráfego RTP real com prazos. [Manifestos e 60 ensaios](evidence/exp-090-throughput.zip)
