# Pesquisa v0.3

| Linha | Estado da primeira etapa | Evidência |
|---|---|---|
| Integridade | Runner, G.711 exaustivo, controles de pipeline, temporização e nova busca de capacidade implementados | [Auditoria](BENCHMARK_INTEGRITY_AUDIT.md), [resultados](PERFORMANCE_RESULTS.md) |
| Scheduler | Cinco estratégias comparadas em 120 medições sem codec no Windows e no Docker | [Temporização e CPU](experiments/EXP-052.md) |
| Arquitetura e afinidade | Topologia Windows/Linux, triagem Ryzen de um e dois workers e confirmação com 90 ensaios sincronizados | [Topologia](CPU_TOPOLOGY_RESEARCH.md), [escalabilidade](MULTICORE_SCALABILITY_REPORT.md) |
| Compilação | Matriz opt-in, especialização estática, instrumentação PGO e validação cruzada | [Matriz](COMPILER_OPTIMIZATION_REPORT.md), [overhead estrutural](SCALAR_OVERHEAD_ANALYSIS.md) |
| Algoritmos | Fusão Phi, busca de pulsos, Pitch Candidate Parallel em quatro larguras SIMD e LPC com estado SoA. A Phi fundida com cópia posterior confirmou ganho no Xeon com voz | [Matemática](G729_MATHEMATICAL_ANALYSIS.md), [pitch](experiments/EXP-054.md), [Fixed Codebook com voz](experiments/EXP-060.md), [SoA](experiments/EXP-056.md) |
| Qualidade | Equivalência com o bcg729. Interoperabilidade com o Annex A nas duas direções em oito trechos de voz | [Validação](AUDIO_QUALITY_VALIDATION.md) · [Voz e Annex A](experiments/EXP-055.md) |
| Linux | Build e validação no Docker e no Xeon. Matriz remota com seis baselines e quatro larguras de Pitch Candidate Parallel | [Fluxo headless](tools/LINUX_LAB.md) · [Matriz Xeon](experiments/EXP-057.md) |

B0 permanece o bcg729 original, B1 representa a melhor build baseline nas condições comparadas e B2 representa a melhor implementação própria validada. O B1 de codificação em um worker no Ryzen é Native+LTO. A primeira matriz Xeon encontrou LTO portátil como B1 de codificação em um worker. A escolha de B2 depende da carga e da confirmação de ganhos com o codec completo. [Experimentos de confirmação](NEXT_EXPERIMENTS.md)
