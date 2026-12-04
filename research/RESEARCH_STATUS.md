# Estado da pesquisa

O EXP-067 foi recuperado e preservado como protótipo. A análise independente confirmou que sua comparação é local ao filtro de síntese LPC. O EXP-068 permanece rejeitado para a matriz densa e carece de código e logs recuperáveis. A branch remota permanece como referência histórica.

A campanha Xeon v0.4 concluiu os quatro conjuntos de throughput e a confirmação de prazos. O ganho de throughput persiste, e as cargas testadas não passaram o critério de prazo nas três repetições. [EXP-069](../experiments/EXP-069-xeon-fused-confirmation.md) · [EXP-074](../experiments/EXP-074-xeon-realtime-confirmation.md)

No Ryzen, Indexed Target Native+LTO ganhou 2,45% no bidirecional na triagem contra o melhor bcg729 da grade. O decoder inteiro AVX2 ganhou 7,16% em decode contra LTO portátil, com resultado bidirecional inconclusivo. Mantemos o melhor bcg729 como controle final. Os worktrees da aproximação N=4 e da poda exata deixam as hipóteses independentes. [EXP-070](../experiments/EXP-070-ryzen-v04-controls.md) · [EXP-071](../experiments/EXP-071-decoder-batched-synthesis.md)
