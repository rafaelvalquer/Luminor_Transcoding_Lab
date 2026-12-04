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

## Perfis nativos do Codex

Os arquivos em [`.codex/agents/`](.codex/agents/) registram os papéis no escopo do projeto. Cada nome corresponde ao nome do perfil Markdown em minúsculas, como `compiler_engineer` e `independent_validation_engineer`. Ao atualizar um perfil, mantenha o texto de `developer_instructions` alinhado ao Markdown correspondente. O modelo e as permissões seguem a configuração da sessão. [Documentação de subagentes do Codex](https://developers.openai.com/codex/subagents)

Na CLI aberta no laboratório, peça a delegação pelo nome do papel. Por exemplo, peça ao `compiler_engineer` para conferir as flags e os hashes de duas builds e ao `independent_validation_engineer` para verificar os traces do mesmo commit. Delimite os arquivos e os critérios de saída de cada frente.

Em 4 de dezembro de 2026, a CLI `0.173.0-alpha.4.1` incluiu os dez nomes de agentes no resultado local de `codex debug prompt-input`. O diagnóstico verificou a descoberta dos papéis de projeto sem abrir sessões de subagentes. O `tomllib` confirmou a sintaxe e a correspondência integral das instruções de cada TOML com seu perfil Markdown.
