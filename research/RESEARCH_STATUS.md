# Estado da pesquisa

O ciclo v0.6.1 começou pela recuperação da integração `00c5770`. A matriz limpa inclui o resíduo AVX2 e mantém a avaliação de Fixed-G1-RCM em separado. A triagem do resíduo já tem evidência pareada de decode no Xeon. A ablação do fixed-wrap, a combinação com pares e a confirmação longa seguem abertas. [Recuperação](../V061_INTEGRATION_RECOVERY.md) · [EXP-081](../experiments/EXP-081-postfilter-residual-avx2.md)

O EXP-067 foi recuperado e preservado como protótipo. A análise independente confirmou que sua comparação é local ao filtro de síntese LPC. O EXP-068 permanece rejeitado para a matriz densa e carece de código e logs recuperáveis. A branch remota permanece como referência histórica.

A campanha Xeon v0.4 concluiu os quatro conjuntos de throughput e a confirmação de prazos. O ganho de throughput persiste, e as cargas testadas não passaram o critério de prazo nas três repetições. [EXP-069](../experiments/EXP-069-xeon-fused-confirmation.md) · [EXP-074](../experiments/EXP-074-xeon-realtime-confirmation.md)

No Ryzen, Indexed Target Native+LTO ganhou 2,45% no bidirecional na triagem contra o melhor bcg729 da grade. O decoder inteiro AVX2 ganhou 7,16% em decode contra LTO portátil, com resultado bidirecional inconclusivo. Mantemos o melhor bcg729 como controle final. Os worktrees da aproximação N=4 e da poda exata deixam as hipóteses independentes. [EXP-070](../experiments/EXP-070-ryzen-v04-controls.md) · [EXP-071](../experiments/EXP-071-decoder-batched-synthesis.md)

O kernel LPC com pares ganhou 8,70% no decoder do Ryzen frente a Native+LTO. O histórico persistente passou nos testes de estado. O pós-filtro domina a amostra instrumentada do decoder e orienta a próxima hipótese exata. [EXP-075](../experiments/EXP-075-decoder-synthesis-pairs.md) · [EXP-079](../experiments/EXP-079-decoder-persistent-history.md)

A poda exata preservou a referência e custou mais CPU que Fused no Xeon. Fixed-G1-RCM manteve a interoperabilidade, com scores perceptuais pendentes. O piloto RTPengine passou ABI, tráfego e rollback e detectou uma diferença de bitstream entre o pacote Debian e uma build upstream LTO. [EXP-072](../experiments/EXP-072-fixed-g1-rcm-n4.md) · [EXP-073](../experiments/EXP-073-exact-pulse-row-bounds.md) · [EXP-080](../experiments/EXP-080-rtpengine-loopback-abi.md)

O EXP-084 adiciona N=2 e N=3 à grade aproximada Fixed-G1-RCM e conserva N=4 para comparação direta. Os ensaios de desempenho e qualidade da grade permanecem pendentes. [EXP-084](../experiments/EXP-084-fixed-g1-rcm-width.md)
