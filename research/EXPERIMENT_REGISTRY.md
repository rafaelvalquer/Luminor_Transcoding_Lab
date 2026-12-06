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
| EXP-081 | `c6aee2b`, `d1b2a1c` | Resíduo AVX2 do pós-filtro | [Ablação e confirmação](../experiments/EXP-081-postfilter-residual-avx2.md). D economizou 2,85% de CPU no bidirecional do Xeon em dez pares. Capacidade sob pacing pendente |
| EXP-082 | `aec5946` | Matemática e AVX2 | [Certificado de energia positiva](../experiments/EXP-082-pulse-gram-positive.md). Cobertura integral em Annex A e voz EN/PT. Regressão de CPU frente a Fused na triagem |
| EXP-083 | `92ea296`, `9ec84df` | Composição exata C1–C8 | [Triagem e confirmação](../experiments/EXP-083-combined-exact-engine.md). C7 e C8 pouparam 6,90% e 7,46% no Xeon. C4 foi o melhor na triagem Ryzen Windows |
| EXP-084 | `0648f70`, `codex/v061-exp084` | Matemática e qualidade | [Fixed-G1-RCM N=2/3/4](../experiments/EXP-084-fixed-g1-rcm-width.md). Interoperabilidade confirmada. Todas as larguras reprovaram na fala limpa |
| EXP-085 | `702c4d5` | Perfil do pós-filtro | [Oito fases instrumentadas](../experiments/EXP-085-postfilter-stage-profile.md). Síntese de curto prazo, tilt e ganho lideraram em três entradas |
| EXP-086 | `codex/v061-exp086` | Controles Debian do RTPengine | [Protocolo](../experiments/EXP-086-rtpengine-debian-controls.md). Hashes iguais em A/B/C/D e rollback com uma, duas e oito chamadas. Carga sustentada e SRTP pendentes |
| EXP-087 | `codex/v061-exp087` | Escalonamento, steal e throttling no Xeon | [Protocolo](../experiments/EXP-087-xeon-scheduler-counters.md). 100 ensaios de escalonamento no Xeon. C7/B1 com voz e checksums iguais, prazos violados em todas as cargas testadas |
| EXP-088 | `codex/v061-exp088` | Capacidade sustentável no Ryzen | [Resultados](../experiments/EXP-088-ryzen-realtime-capacity.md). 30 ensaios por lei, PCMA e PCMU. Nenhuma carga de 6.000 a 10.000 chamadas passou |
| EXP-089 | `a955d27`, `86ca1be` | Ocupação do decoder com pacing | [Triagem Ryzen](../experiments/EXP-089-paced-decoder-occupancy.md). 144 ensaios, fração de quadros SIMD de 0% a 80% |
| EXP-090 | `1d5c733`, `14383de` | Síntese AVX2 para lotes parciais | [Triagem com pacing e throughput](../experiments/EXP-090-partial-decoder-synthesis.md). Economia de 7,09% e 8,02% no decode com lotes de quatro e seis |
| EXP-091 | `codex/v061-exp091` | Síntese de curto prazo do pós-filtro | [Gate e contrastes](../experiments/EXP-091-batched-postfilter-synthesis.md). Gate O3 e Native+LTO passou. Redução de CPU no Ryzen de 11,41% em decode e 1,51% no bidirecional contra o braço em pares |
| EXP-092 | `c665bde` | Matemática e encoder | [Limite por passagem](../experiments/EXP-092-whole-pass-bound.md). Exatidão conferida e descarte previsto abaixo de 0,34% em voz real |
| EXP-093 | `7c4bf45` | Compiladores e Xeon | [Matriz com voz](../experiments/EXP-093-xeon-voice-pgo.md). LTO portátil liderou encode e bidirecional. Síntese de curto prazo economizou 4,82% contra o B1 bidirecional |
| EXP-094 | `codex/v061-exp094` | Síntese de curto prazo em lotes parciais | [Protótipo e contrastes](../experiments/EXP-094-partial-postfilter-synthesis.md). Gate exato no Xeon e economia de 1,97% frente a C7 no bidirecional |
| EXP-095 | `codex/v061-exp095` | Escalonamento multicore | [Fases dos workers](../experiments/EXP-095-worker-phase-offsets.md). CPU menor nos três pares PCMA. Resultado inconclusivo para prazos e nenhuma capacidade confirmada |
| EXP-096 | `6d6eb92` | Matemática e qualidade | [Fixed-G1-RCM N=5](../experiments/EXP-096-fixed-g1-rcm-n5.md). Interoperabilidade passou. A margem ViSQOL em fala limpa reprovou em EN e PT |
| EXP-097 | `codex/v061-exp097` | Recorrência de ganho do pós-filtro | [Primitiva e oráculo](../experiments/EXP-097-postfilter-agc-recurrence.md). Oráculo passou em GCC, Clang e MinGW. Primitiva isolada |
| EXP-098 | `fefc290` | Decoder persistente | [Ciclo de vida e lanes](../experiments/EXP-098-decoder-context-lifecycle.md). Gate de recriação e estado integrado |
| EXP-099 | `codex/v061-exp099` | Compiladores e validação | [Controle PGO portátil](../experiments/EXP-099-portable-pgo.md). Gate exato no Xeon e 120 ensaios. PGO portátil economizou 4,86% de CPU em decode frente a LTO |
| EXP-100 | `cbe4eb5` | AGC em lote | [Ablação Xeon](../experiments/EXP-100-batched-postfilter-agc.md). Gate exato e economia de 3,77% em decode e 0,45% no bidirecional |
| EXP-101 | `codex/v061-exp101` | Estatística e Xeon | [Confirmação balanceada](../experiments/EXP-101-xeon-balanced-confirmation.md). 36 ensaios. Curto prazo parcial economizou 8,67% frente a B1 e 1,92% frente a C7 |
| EXP-102 | `codex/v061-exp102` | Interpolação fracionária do codebook adaptativo | [Protótipo e gate](../experiments/EXP-102-adaptive-fractional-interpolation.md). Oráculo e traces passaram no CI. Contraste de CPU com voz pendente |
| EXP-103 | `codex/v061-exp103` | Escalonamento em tempo real | [Diagnóstico da espera](../experiments/EXP-103-wake-diagnostics.md). Contagem e métricas passaram no CI. Custo da instrumentação sob carga pendente |
| EXP-104 | `codex/v061-exp104` | SRTP SDES no RTPengine | [Piloto](../experiments/EXP-104-rtpengine-sdes.md). A/B/C/D e rollback passaram em RTP e SRTP com duas e oito chamadas |

Os experimentos anteriores ficam em [experiments/](../experiments/). O próximo identificador será confirmado contra as referências Git e o registro antes de uso.
