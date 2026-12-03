# Pesquisa v0.3

| Linha | Estado da primeira etapa | Evidência |
|---|---|---|
| Integridade | Runner, G.711 exaustivo, controles de pipeline, temporização e nova busca de capacidade implementados | [Auditoria](BENCHMARK_INTEGRITY_AUDIT.md), [resultados](PERFORMANCE_RESULTS.md) |
| Scheduler | Cinco estratégias comparadas em 120 medições sem codec no Windows e no Docker | [Temporização e CPU](experiments/EXP-052.md) |
| Arquitetura e afinidade | Topologia Windows/Linux, triagem Ryzen de um e dois workers e confirmação com 90 ensaios sincronizados | [Topologia](CPU_TOPOLOGY_RESEARCH.md), [escalabilidade](MULTICORE_SCALABILITY_REPORT.md) |
| Compilação | Matriz opt-in, especialização estática, instrumentação PGO e validação cruzada | [Matriz](COMPILER_OPTIMIZATION_REPORT.md), [overhead estrutural](SCALAR_OVERHEAD_ANALYSIS.md) |
| Algoritmos | Revisão de pitch e codebooks, fusão de Phi e três ablações de busca de pulsos com equivalência integral | [Matemática](G729_MATHEMATICAL_ANALYSIS.md), [literatura](SCIENTIFIC_LITERATURE_REVIEW.md), [fusão Phi](experiments/EXP-050.md), [busca por pista](experiments/EXP-051.md) |
| Qualidade | Comparação byte a byte com o bcg729 nos ambientes executados | [Validação](AUDIO_QUALITY_VALIDATION.md) |
| Linux | Build e validação no Docker. Inventário Intel confirmado por SSH | [Fluxo headless](tools/LINUX_LAB.md) |

B0 permanece o bcg729 original, B1 representa a melhor build baseline confirmada em condições equivalentes e B2 representa a melhor implementação própria validada. Na confirmação no Ryzen, o baseline Native+LTO superou Combined Native+LTO. A escolha de B1 e B2 para Intel permanece em aberto. A próxima etapa depende da sincronização de fontes com a AWS e de uma janela para medições que compartilham a CPU com os serviços identificados. [Experimentos de confirmação](NEXT_EXPERIMENTS.md)
