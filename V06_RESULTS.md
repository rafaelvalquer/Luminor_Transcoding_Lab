# Resultados da pesquisa v0.6

## Consolidação inicial

Os dados v0.4 foram recuperados do pacote de evidências e da campanha AWS. O ensaio Intel usou 200 chamadas, um worker físico, 120 s por braço e 15 s de aquecimento. Os resultados de codificação e bidirecional foram medidos em séries próprias de dez pares.

| Engine | CPU encoder | CPU decoder | CPU bidirecional | Throughput bidirecional | Economia vs B1 | Bit-exact | Chamadas sustentáveis |
|---|---:|---:|---:|---:|---:|---|---:|
| Xeon bcg729 LTO portátil, B1 | 19,984 µs | | 12,385 µs | 80.729 quadros/s | | Referência | |
| Xeon Pulse Pairs Fused LTO | 19,001 µs | | 11,881 µs | 84.155 quadros/s | 4,16% no bidirecional | Gate diferencial v0.4 | |
| Ryzen Docker bcg729 LTO, controle | 11,655 µs | | 7,167 µs | 139.519 quadros/s | | Referência | |
| Ryzen Docker Indexed Target LTO | 10,828 µs | | 6,740 µs | 148.346 quadros/s | 5,71% no bidirecional | Gate diferencial v0.4 | |

No Xeon, o IC pareado de 95% no bidirecional foi de 3,66% a 4,33%, e a razão mediana de throughput foi 1,0434. A mediana de economia foi 3,93% nos cinco pares anteriores à queda de SSH e 4,24% nos cinco pares retomados. Os hashes de ambos os executáveis, o corpus `28edc477244318f0`, a CPU lógica 0 e a alternância de ordem foram conferidos nos dois blocos. Esses números equivalem a cerca de 404 e 421 chamadas sem pacing, respectivamente. As medições no Docker usaram rodadas de oito segundos. [Relatório v0.4](V04_RESULTS.md)

Com dois workers SMT no Xeon, a fundida economizou 13,71% em codificação e 3,58% no bidirecional nos dez pares de 120 s. No Windows, Indexed Target Native+LTO economizou 2,06% em codificação e 2,45% no bidirecional ante o melhor bcg729 da grade, também Native+LTO. O contraste com LTO portátil em ambos os braços foi de 6,01% e 4,55%, respectivamente. Os ensaios Windows foram de seis segundos por braço. [Xeon, EXP-069](experiments/EXP-069-xeon-fused-confirmation.md) · [Ryzen, EXP-070](experiments/EXP-070-ryzen-v04-controls.md)

No Xeon, Indexed Target LTO portátil elevou o custo de CPU em 6,79% no encoder e 8,36% no bidirecional frente ao controle LTO. A variante Fused confirmou a direção favorável nas mesmas séries de 5 s. [Xeon, EXP-076](experiments/EXP-076-xeon-indexed-target.md)

## Auditoria do EXP-067 e EXP-068

Do EXP-067 foram recuperados o protótipo e os resultados publicados em EPYC. A mediana pareada recalculada da tabela é 4,742× para o filtro isolado. O EXP-068 está preservado como resultado negativo. Seus tempos correspondem a cerca de 22–23% menos matrizes por segundo, com implementação e logs ausentes no Git auditado. [Auditoria da branch](V06_BRANCH_AUDIT.md)

A pesquisa v0.6 foi incorporada pela integração `00c5770`, com marcadores de conflito corrigidos no ciclo v0.6.1. O laboratório conserva a versão de execução 0.4.0 e o esquema de métricas 3. Os hashes das builds históricas constam dos respectivos manifestos de evidência. [Recuperação v0.6.1](V061_INTEGRATION_RECOVERY.md)

## Decoder inteiro e prazos

No Ryzen Windows, o decoder em lote AVX2 com LTO portátil poupou 7,16% de CPU ante o controle portátil nos dez pares de decodificação. O resultado bidirecional de 0,87% [−0,20%, 3,95%] ficou inconclusivo. O microkernel com transposição reproduziu 4,15×. Os três braços produziram o mesmo trace, e os estados monitorados passaram na comparação direta. [EXP-071](experiments/EXP-071-decoder-batched-synthesis.md)

No Xeon, B1 e Fused ficaram sem capacidade sustentável confirmada em três repetições de 60 s por carga. Os 36 ensaios entregaram todos os pacotes, com atrasos já na menor carga confirmada, de 40 chamadas. A alteração do limite de CPU entre 60% e 95% preserva a conclusão. [EXP-074](experiments/EXP-074-xeon-realtime-confirmation.md)

No Ryzen, a síntese em pares ganhou 8,70% [6,89%, 10,35%] de CPU no decoder frente a Native+LTO e apresentou resultado bidirecional inconclusivo. A validação inclui estados, Annex A e o corpus ampliado de 28.625 quadros. [EXP-075](experiments/EXP-075-decoder-synthesis-pairs.md)

No diagnóstico do Xeon com 40 chamadas, o timer adaptativo consumiu mais CPU que o nativo na mesma prioridade. Em ambas as políticas, Fused teve um ensaio com atraso em três repetições de 20 s. [EXP-077](experiments/EXP-077-xeon-jitter-policy.md)

A poda exata descartou 22,07% a 25,14% das linhas nos corpora de voz. No Xeon, acrescentou 2,11% de CPU em encode e 1,82% no bidirecional frente a Fused. Fused segue como candidato no Xeon. [EXP-073](experiments/EXP-073-exact-pulse-row-bounds.md)

No Ryzen, Indexed Target escalou 14,29× em 16 núcleos físicos e 16,57× com 32 workers. O piloto RTPengine confirmou a troca da biblioteca e o rollback em contêiner. O bitstream G.729 da build upstream com LTO divergiu do pacote Debian. [EXP-078](experiments/EXP-078-ryzen-ccd-smt.md) · [EXP-080](experiments/EXP-080-rtpengine-loopback-abi.md)

O histórico persistente passou no gate exato, com evidência de economia em decode e efeito bidirecional inconclusivo no Ryzen. O resíduo AVX2 no Xeon economizou 6,57% [6,45%, 6,67%] no braço de decode e 1,05% [−1,53%, 1,34%] no bidirecional, em triagem LTO portátil. Fused e Indexed Target seguem candidatos de suas plataformas, a síntese e o resíduo seguem experimentais e a poda atual fica rejeitada por custo. [EXP-079](experiments/EXP-079-decoder-persistent-history.md) · [EXP-081](experiments/EXP-081-postfilter-residual-avx2.md)

## Combinações exatas e ocupação

No Xeon, a confirmação bidirecional de dez rodadas de 120 s mediu 6,90% [6,65%, 7,56%] de economia com C7 e 7,46% [7,05%, 7,77%] com C8. A diferença direta atribuível ao histórico persistente ficou inconclusiva. No Ryzen Windows, a triagem de cinco pares mediu 5,88% para C4 e 5,84% para C7. A confirmação Xeon mede vazão sem pacing. [EXP-083](experiments/EXP-083-combined-exact-engine.md)

No Ryzen, a síntese para lotes parciais cobriu todos os quadros em 30 ms na grade escalonada com limite oito. Em throughput, reduziu CPU de decode em 7,09% (lote quatro) e 8,02% (lote seis) contra a mesma variante com síntese escalar nesses tamanhos. A capacidade sustentável sob carga segue em avaliação. [EXP-089](experiments/EXP-089-paced-decoder-occupancy.md) · [EXP-090](experiments/EXP-090-partial-decoder-synthesis.md)

O certificado de positividade de Gram passou no gate exato e apresentou regressão de CPU na triagem. O perfil do pós-filtro apontou síntese de curto prazo, tilt e controle de ganho como as fases com maior custo instrumentado em inglês, português e ruído. [EXP-082](experiments/EXP-082-pulse-gram-positive.md) · [EXP-085](experiments/EXP-085-postfilter-stage-profile.md)

As três larguras Fixed-G1-RCM passaram nos testes de interoperabilidade e falharam na margem ViSQOL de fala limpa nos dois idiomas. O RTPengine entregou os mesmos 200 payloads de voz por direção em todos os braços com revisão Debian comum, inclusive no rollback. [EXP-084](experiments/EXP-084-fixed-g1-rcm-width.md) · [EXP-086](experiments/EXP-086-rtpengine-debian-controls.md)

Dos 100 ensaios de escalonamento da AWS, dois tiveram atrasos e apresentaram steal observável. Nenhum ensaio registrou perdas. A associação orienta a investigação de jitter. A síntese de curto prazo em lote passou no gate O3 de PCM, bitstream e estado no Ryzen, com 3.250 execuções do novo kernel. [EXP-087](experiments/EXP-087-xeon-scheduler-counters.md) · [EXP-091](experiments/EXP-091-batched-postfilter-synthesis.md)

No pacing de voz do Xeon, B1 e C7 entregaram todos os pacotes com hashes iguais e violaram prazos em cada carga testada de 20, 40 e 80 chamadas. A triagem da síntese do pós-filtro em lote no Ryzen economizou 11,41% em decode e 1,51% no bidirecional frente a resíduo AVX2 com síntese LPC em pares. O RTPengine preservou hashes por chamada e ordinal em duas e oito chamadas, incluindo recriação de uma delas. [EXP-086](experiments/EXP-086-rtpengine-debian-controls.md) · [EXP-087](experiments/EXP-087-xeon-scheduler-counters.md) · [EXP-091](experiments/EXP-091-batched-postfilter-synthesis.md)

Na matriz com voz do Xeon, LTO portátil teve 12,220 µs por quadro no bidirecional. A síntese de curto prazo com as mesmas flags teve 11,650 µs, economia pareada de 4,82% [4,65%, 4,94%]. Frente a Native+LTO+PGO, a economia foi de 12,58% [12,40%, 12,75%]. As comparações são de throughput. [EXP-093](experiments/EXP-093-xeon-voice-pgo.md)

Na ablação de ISA e PGO do Xeon, PGO portátil obteve 4,239 µs/quadro no decode, economia pareada de 4,86% frente a LTO portátil. Em encode e bidirecional, LTO portátil teve as menores medianas da grade. [EXP-099](experiments/EXP-099-portable-pgo.md)

Fused com síntese parcial de curto prazo economizou 1,97% frente a C7 na triagem do Xeon. AGC vetorizado acrescentou 3,77% de economia em decode e 0,45% no bidirecional contra seu controle em pares. No Ryzen, PCMA concluiu 30 ensaios sem capacidade sustentável confirmada. [EXP-094](experiments/EXP-094-partial-postfilter-synthesis.md) · [EXP-100](experiments/EXP-100-batched-postfilter-agc.md) · [EXP-088](experiments/EXP-088-ryzen-realtime-capacity.md)
