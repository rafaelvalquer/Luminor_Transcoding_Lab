# Estado da pesquisa

O ciclo v0.6.1 recuperou a integração em `b3ee113`, aprovado no CI das três plataformas. No EXP-081, o resíduo com síntese em pares economizou 2,85% de CPU no bidirecional do Xeon em confirmação de dez pares de 120 s, com IC95% de 2,59% a 3,30%. O gate diferencial de PCM, bitstream e estado passou. Capacidade sob pacing e combinações por arquitetura seguem abertas. [Recuperação](../V061_INTEGRATION_RECOVERY.md) · [EXP-081](../experiments/EXP-081-postfilter-residual-avx2.md)

O EXP-067 foi recuperado e preservado como protótipo. A análise independente confirmou que sua comparação é local ao filtro de síntese LPC. O EXP-068 permanece rejeitado para a matriz densa e carece de código e logs recuperáveis. A branch remota permanece como referência histórica.

A campanha Xeon v0.4 concluiu os quatro conjuntos de throughput e a confirmação de prazos. O ganho de throughput persiste, e as cargas testadas não passaram o critério de prazo nas três repetições. [EXP-069](../experiments/EXP-069-xeon-fused-confirmation.md) · [EXP-074](../experiments/EXP-074-xeon-realtime-confirmation.md)

No Ryzen, Indexed Target Native+LTO ganhou 2,45% no bidirecional na triagem contra o melhor bcg729 da grade. O decoder inteiro AVX2 ganhou 7,16% em decode contra LTO portátil, com resultado bidirecional inconclusivo. Mantemos o melhor bcg729 como controle final. Os worktrees da aproximação N=4 e da poda exata deixam as hipóteses independentes. [EXP-070](../experiments/EXP-070-ryzen-v04-controls.md) · [EXP-071](../experiments/EXP-071-decoder-batched-synthesis.md)

O kernel LPC com pares ganhou 8,70% no decoder do Ryzen frente a Native+LTO. O histórico persistente passou nos testes de estado. O pós-filtro domina a amostra instrumentada do decoder e orienta a próxima hipótese exata. [EXP-075](../experiments/EXP-075-decoder-synthesis-pairs.md) · [EXP-079](../experiments/EXP-079-decoder-persistent-history.md)

A poda exata preservou a referência e custou mais CPU que Fused no Xeon. O piloto RTPengine passou ABI, tráfego e rollback e detectou uma diferença de bitstream entre o pacote Debian e uma build upstream LTO. [EXP-072](../experiments/EXP-072-fixed-g1-rcm-n4.md) · [EXP-073](../experiments/EXP-073-exact-pulse-row-bounds.md) · [EXP-080](../experiments/EXP-080-rtpengine-loopback-abi.md)

O EXP-082 certificou todos os subquadros dos corpora conferidos e elevou o custo pareado no Ryzen. O EXP-083 confirmou 6,90% de economia de CPU em C7 e 7,46% em C8 no bidirecional Xeon, com dez rodadas de 120 s. No Ryzen Windows, C4 liderou a triagem com 5,88%. [EXP-082](../experiments/EXP-082-pulse-gram-positive.md) · [EXP-083](../experiments/EXP-083-combined-exact-engine.md)

O EXP-089 registrou a diferença de ocupação conforme ptime. O EXP-090 testou preenchimento zero em quatro a sete pistas, com equivalência de PCM, bitstream e estado e economia no throughput de lotes parciais. O perfil do EXP-085 localizou a síntese de curto prazo como a etapa de maior custo instrumentado do pós-filtro. [EXP-089](../experiments/EXP-089-paced-decoder-occupancy.md) · [EXP-090](../experiments/EXP-090-partial-decoder-synthesis.md) · [EXP-085](../experiments/EXP-085-postfilter-stage-profile.md)

As larguras Fixed-G1-RCM N=2, N=3 e N=4 passaram na interoperabilidade do EXP-084 e reprovaram na margem ViSQOL de fala limpa nos dois idiomas. Percepção e desempenho permanecem critérios distintos. [EXP-072](../experiments/EXP-072-fixed-g1-rcm-n4.md) · [EXP-084](../experiments/EXP-084-fixed-g1-rcm-width.md)

A confirmação de prazos continua sem capacidade sustentável no Xeon. B1 e C7 concordaram em todos os hashes no pacing, com atrasos nas três cargas oferecidas. [EXP-087](../experiments/EXP-087-xeon-scheduler-counters.md)

O EXP-092 observou o limiar para descartar passagens completas da busca de pulsos. O trace e os vetores passaram, e a incidência de descarte previsto ficou abaixo de 0,34% nos dois corpora de voz. [EXP-092](../experiments/EXP-092-whole-pass-bound.md)

O N=5 do EXP-096 passou na interoperabilidade com ITU e reprovou na margem ViSQOL de fala limpa em inglês e português. A aproximação segue fora dos candidatos à promoção. CPU, frequência de fallback e escuta controlada permanecem sem medição. [EXP-096](../experiments/EXP-096-fixed-g1-rcm-n5.md)

A matriz com voz do EXP-093 manteve LTO portátil como B1 bidirecional no Xeon. Native+PGO liderou o decode entre os controles. A síntese de curto prazo LTO economizou 22,12% no decode contra esse controle de direção e 4,82% no bidirecional contra LTO portátil upstream. [EXP-093](../experiments/EXP-093-xeon-voice-pgo.md)

O controle PGO portátil do EXP-099 preservou PCM, bitstream e estado e economizou 4,86% em decode frente ao LTO portátil no Xeon. O melhor B1 bidirecional validado continua sendo LTO portátil. [EXP-099](../experiments/EXP-099-portable-pgo.md)

O EXP-094 economizou 1,97% frente a C7. O AGC do EXP-100 economizou 3,77% no decode e 0,45% no bidirecional frente ao seu controle. No Ryzen, os 60 ensaios PCMA e PCMU terminaram sem capacidade sustentável confirmada de 6.000 a 10.000 chamadas. [EXP-094](../experiments/EXP-094-partial-postfilter-synthesis.md) · [EXP-100](../experiments/EXP-100-batched-postfilter-agc.md) · [EXP-088](../experiments/EXP-088-ryzen-realtime-capacity.md)

O EXP-102 passou no oráculo da interpolação AVX2 e nos traces do codec. O EXP-103 passou na validação dos contadores que separam atraso antes da espera e retorno tardio. No EXP-101, o curto prazo parcial confirmou economia de CPU de 8,67% frente a B1 e 1,92% frente a C7 em 36 ensaios balanceados no Xeon. [EXP-102](../experiments/EXP-102-adaptive-fractional-interpolation.md) · [EXP-103](../experiments/EXP-103-wake-diagnostics.md) · [EXP-101](../experiments/EXP-101-xeon-balanced-confirmation.md)

No EXP-095, distribuir as fases reduziu CPU nos três pares PCMA a 6.000 chamadas no Ryzen. Os atrasos e o P99,9 melhoraram em dois pares, com perda de 636 pacotes no terceiro ensaio distribuído. As duas configurações ficaram sem capacidade sustentável nessa carga. [EXP-095](../experiments/EXP-095-worker-phase-offsets.md)

O EXP-104 confirmou áudio com RTP e SRTP e recriação de sessão em contêiner isolado. Os 20 ensaios cobriram A/B/C/D e rollback com duas e oito chamadas, com hashes de payload idênticos e zero falhas de autenticação. [EXP-104](../experiments/EXP-104-rtpengine-sdes.md)

No EXP-103, nenhum dos 24 ensaios a 4.000 chamadas perdeu pacotes no Ryzen, e todos tiveram violações de prazo. O P99 foi maior na classe de fases já atrasadas antes do temporizador em todas as combinações instrumentadas. O custo da instrumentação ficou inconclusivo. [EXP-103](../experiments/EXP-103-wake-diagnostics.md)
