# Registro de experimentos

| ID | Referência de origem | Responsáveis | Hipótese e resultado |
|---|---|---|---|
| EXP-060 a EXP-066 | `main` v0.4.0, `43ead95` | Pesquisa v0.4 | [Phi, correlação alvo–impulso e voz](../V04_RESULTS.md) |
| EXP-067 | `rnd/exp-067-decoder-synthesis-soa-avx2`, `713edfc` até `1355a95` | Autoria histórica no Git. Revisão do kernel e das evidências na v0.6 | [Síntese LPC de oito canais](../experiments/EXP-067-decoder-synthesis-soa-avx2.md). Resultado inicial de microkernel |
| EXP-068 | `rnd/exp-067-decoder-synthesis-soa-avx2`, `fca5fed` | Autoria histórica no Git. Revisão das evidências na v0.6 | [Prefixos Phi densos](../experiments/EXP-068-phi-prefix-avx2-triage.md). Regressão registrada |
| EXP-069 | `codex/v06-integration`, binários de `2b76a1e` | Orquestração e auditoria de capacidade | [Confirmação prolongada no Xeon](../experiments/EXP-069-xeon-fused-confirmation.md). Ganho de throughput confirmado com um worker e com SMT |
| EXP-070 | `codex/v06-integration`, build em `fe83a9a` | Compilação e análise pareada | [B0, B1 e Indexed Target no Ryzen](../experiments/EXP-070-ryzen-v04-controls.md). Ganho de 2,45% contra Native+LTO no bidirecional curto |

Os experimentos anteriores ficam em [experiments/](../experiments/). O próximo identificador será confirmado contra as referências Git e o registro antes de uso.
