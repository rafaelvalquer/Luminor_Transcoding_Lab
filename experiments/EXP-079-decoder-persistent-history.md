# EXP-079 · Histórico de síntese persistente no decoder

O candidato armazena os dez últimos valores da síntese de cada lane em SoA. No laboratório, cada grupo de calls mantém contextos, buffers de saída e vetor de lanes desde a preparação até o fim da sessão. A cada quadro, atualiza o ponteiro do payload. Lanes reordenadas recompõem o histórico canônico. SID, perdas ou reset exigem invalidar o cache associado. A referência AoS continua atualizada para transições de codec, leitura pelo pós-filtro e fallback escalar. Os estados de chamadas distintas continuam separados.

O trace Windows GCC LTO reproduziu o bcg729 em 21.504 quadros, com comparação de estados. Houve 1.625 lotes completos e 800 reutilizações do histórico entre quadros, com permutação de lanes e transições de VAD e perda. Annex A e os 25.704 quadros de voz de referência também passaram. No smoke de 16 chamadas alinhadas, MC4 usou 400 lotes escalares, MC8 usou 200 lotes de oito, e o máximo pedido de 16 foi processado como dois grupos de oito. Os dois últimos reutilizaram histórico em 198 lotes. A medição do novo kernel é de oito lanes.

## Instrumentação inicial

Amostra de 3 s por build em decode, LTO portátil Windows, com lotes cheios. Os valores em ns por quadro são tempos instrumentados. `Postfilter` inclui pós-processamento e escrita PCM. A atualização de estado do candidato inclui cópias do histórico em SoA e atualização AoS.

| Etapa | Pares temporários | Histórico persistente |
|---|---:|---:|
| Preparação do decoder | 522,0 | 534,3 |
| Transposição de entrada | 42,6 | 31,8 |
| Síntese LPC | 48,7 | 48,5 |
| Atualização de estado | 9,7 | 18,5 |
| Distribuição da síntese | 45,5 | 45,2 |
| Postfilter e pós-processamento | 1.324,1 | 1.302,0 |

A instrumentação localiza o custo da preparação e do pós-filtro. A comparação por CPU e throughput usa séries de builds sem instrumentação no Ryzen e no Xeon.

## Throughput no Xeon

O Xeon 8259CL executou dez rodadas alternadas por direção com LTO portátil, um worker na CPU lógica 0, 200 chamadas PCMA, a voz inglesa de fingerprint `28edc477244318f0` e 5 s de medição após 2 s de aquecimento. A campanha completou o gate de trace e estados, e a carga sem pacing atingiu lotes completos nos braços AVX2.

| Direção | bcg729 LTO | Pares temporários | Histórico persistente | Economia persistente vs bcg729 (IC95%) | Throughput vs bcg729 |
|---|---:|---:|---:|---:|---:|
| Decode | 4,458 µs | 4,111 µs | 4,080 µs | 8,45% [8,39%, 8,62%] | +9,23% |
| Bidirecional | 12,219 µs | 12,016 µs | 12,025 µs | 1,55% [1,41%, 1,88%] | +1,57% |

O armazenamento persistente economizou 0,80% [0,64%, 1,89%] contra a mesma síntese sem cache em decode. No bidirecional, o resultado dessa ablação foi −0,02% [−0,21%, 0,18%]. A comparação mais ampla com bcg729 inclui o agrupamento e o kernel em pares. [Trace, dados do Xeon e perfil inicial](evidence/exp-079-decoder-persistent.zip)

## Triagem no Ryzen

Com LTO portátil, 200 chamadas, um worker e dez rodadas de cinco segundos por direção, o histórico persistente poupou 9,36% [8,57%, 10,30%] de CPU em decode contra o controle. A diferença de 0,76% frente aos pares temporários ficou inconclusiva. No bidirecional, o efeito contra bcg729 foi de 0,53% [−0,01%, 2,13%]. O arquivo de evidências inclui as duas séries Ryzen, Annex A, voz, os perfis e os lotes MC4, MC8 e MC16. [Evidência bruta](evidence/exp-079-decoder-persistent.zip)
