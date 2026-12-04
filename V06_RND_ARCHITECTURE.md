# Organização da pesquisa v0.6

O coordenador escolhe frentes independentes, preserva a ordem de medição em cada host e recebe os artefatos para revisão. A atribuição inicial separou auditoria do decoder, prova matemática e revisão das evidências. Nenhum dos agentes paralelos desta auditoria executou benchmarks no hardware compartilhado.

| Papel | Perfil |
|---|---|
| Coordenação | [R&D Orchestrator](research/agent_profiles/RND_ORCHESTRATOR.md) |
| DSP e codecs | [DSP Codec Engineer](research/agent_profiles/DSP_CODEC_ENGINEER.md) |
| Matemática | [Mathematical Researcher](research/agent_profiles/MATHEMATICAL_RESEARCHER.md) |
| Literatura e anterioridade | [Codec Researcher](research/agent_profiles/CODEC_RESEARCHER.md) |
| SIMD e CPU | [SIMD Microarchitecture Engineer](research/agent_profiles/SIMD_MICROARCH_ENGINEER.md) |
| Compiladores | [Compiler Engineer](research/agent_profiles/COMPILER_ENGINEER.md) |
| Tempo real | [Multicore Realtime Engineer](research/agent_profiles/MULTICORE_REALTIME_ENGINEER.md) |
| Estatística | [Benchmark Statistics Engineer](research/agent_profiles/BENCHMARK_STATISTICS_ENGINEER.md) |
| RTPengine | [RTPengine Integration Engineer](research/agent_profiles/RTPENGINE_INTEGRATION_ENGINEER.md) |
| Revisão | [Independent Validation Engineer](research/agent_profiles/INDEPENDENT_VALIDATION_ENGINEER.md) |

Cada frente recebe um baseline, um protocolo e um critério de saída. A revisão checa resultados brutos e divergências antes de mudar o status de um candidato. A memória indexa hipóteses, protótipos, resultados, fontes e decisões para que o próximo ciclo possa reproduzir a pesquisa.
