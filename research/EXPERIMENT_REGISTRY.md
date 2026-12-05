# Registro de experimentos

| ID | Referência de origem | Responsáveis | Hipótese e resultado |
|---|---|---|---|
| EXP-060 a EXP-066 | `main` v0.4.0, `43ead95` | Pesquisa v0.4 | [Phi, correlação alvo–impulso e voz](../V04_RESULTS.md) |
| EXP-067 | `rnd/exp-067-decoder-synthesis-soa-avx2`, `713edfc` até `1355a95` | Autoria histórica no Git. Revisão do kernel e das evidências na v0.6 | [Síntese LPC de oito canais](../experiments/EXP-067-decoder-synthesis-soa-avx2.md). Resultado inicial de microkernel |
| EXP-068 | `rnd/exp-067-decoder-synthesis-soa-avx2`, `fca5fed` | Autoria histórica no Git. Revisão das evidências na v0.6 | [Prefixos Phi densos](../experiments/EXP-068-phi-prefix-avx2-triage.md). Regressão registrada |
| EXP-069 | `codex/v06-integration`, binários de `2b76a1e` | Orquestração e auditoria de capacidade | [Confirmação prolongada no Xeon](../experiments/EXP-069-xeon-fused-confirmation.md). Ganho de throughput confirmado com um worker e com SMT |
| EXP-070 | `codex/v06-integration`, build em `fe83a9a` | Compilação e análise pareada | [B0, B1 e Indexed Target no Ryzen](../experiments/EXP-070-ryzen-v04-controls.md). Ganho de 2,45% contra Native+LTO no bidirecional curto |
| EXP-071 | `codex/v06-integration`, núcleo em `fd745e5` | Decoder, auditoria independente e medição | [Síntese em lote no decoder completo](../experiments/EXP-071-decoder-batched-synthesis.md). Ganho de 7,16% com lotes cheios no decode portátil. Bidirecional inconclusivo |
| EXP-072 | `e98d1b9` | Matemática e qualidade | [Fixed-G1-RCM N=4](../experiments/EXP-072-fixed-g1-rcm-n4.md). Interoperabilidade testada, triagem perceptual pendente |
| EXP-073 | `944aa1c` | Matemática e benchmark | [Poda exata de linhas](../experiments/EXP-073-exact-pulse-row-bounds.md). Pruning medido e custo superior a Fused no Xeon |
| EXP-074 | `codex/v06-integration`, binários de `2b76a1e` | Tempo real e auditoria dos dados | [Confirmação de prazos Xeon](../experiments/EXP-074-xeon-realtime-confirmation.md). Capacidade ainda indeterminada |
| EXP-075 | `codex/v06-integration` | Microarquitetura e decoder | [Síntese de pares de taps AVX2](../experiments/EXP-075-decoder-synthesis-pairs.md). Economia de 8,70% no decoder contra Native+LTO |
| EXP-076 | `codex/v04-confirmation`, build a partir de `43ead95` | Compilação, metodologia | [Indexed Target no Xeon](../experiments/EXP-076-xeon-indexed-target.md). Regressão na triagem Intel |
| EXP-077 | Binários congelados do EXP-069 | Tempo real e microarquitetura | [Prioridade e temporizador no Xeon](../experiments/EXP-077-xeon-jitter-policy.md). A espera adaptativa elevou CPU sem aumentar as aprovações da triagem |
| EXP-078 | Binários Native+LTO do EXP-070 | Topologia e microarquitetura | [CCD e SMT no Ryzen](../experiments/EXP-078-ryzen-ccd-smt.md). Ganho agregado de 15,93% do candidato ao ir de 16 a 32 workers |
| EXP-079 | `codex/v06-integration` | Estado SoA e microarquitetura | [Histórico de síntese persistente](../experiments/EXP-079-decoder-persistent-history.md). Trace e Annex A passaram. Throughput em execução |
| EXP-080 | `codex/v06-integration` | Integração de RTP | [ABI e loopback de RTPengine](../experiments/EXP-080-rtpengine-loopback-abi.md). Transporte e rollback conferidos, divergência de bitstream em investigação |
| EXP-081 | `c6aee2b` | Resíduo AVX2 do pós-filtro | [Triagem exata](../experiments/EXP-081-postfilter-residual-avx2.md). Economia de CPU em decode no Xeon, bidirecional inconclusivo. Ablações e confirmação pendentes |
| EXP-089 | `codex/v061-p3-occupancy` | Ocupação do decoder com pacing | [Protocolo](../experiments/EXP-089-paced-decoder-occupancy.md). Lotes alinhados e escalonados, SIMD e fallback |
| EXP-090 | `codex/v061-exp090` | Síntese AVX2 para lotes parciais | [Hipótese](../experiments/EXP-090-partial-decoder-synthesis.md). Preenchimento zero em quatro a sete lanes e gate do estado |
| EXP-091 | `codex/v061-exp091` | Síntese de curto prazo do pós-filtro | [Gate e contrastes](../experiments/EXP-091-batched-postfilter-synthesis.md). Trace O3 passou com 3.250 lotes AVX2. Triagem cronometrada pendente |

Os experimentos anteriores ficam em [experiments/](../experiments/). O próximo identificador será confirmado contra as referências Git e o registro antes de uso.
