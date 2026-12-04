# Trabalho no Luminor Transcoding Lab

- Abra cada ciclo pelo [estado da pesquisa](research/RESEARCH_STATUS.md), pelo [registro de experimentos](research/EXPERIMENT_REGISTRY.md) e pelo Git. Reserve o próximo ID depois de conferir as referências disponíveis.
- Coordene as frentes pelos [perfis em research/agent_profiles](V06_RND_ARCHITECTURE.md). Isole alterações concorrentes em worktrees, mantenha um benchmark por host e peça revisão independente para conclusões de equivalência e promoção.
- Preserve bcg729 upstream como B0 e o melhor controle validado por arquitetura como B1. Use flags, corpus, afinidade e configuração comuns no contraste. Registre código, hashes e resultados brutos.
- Separe hipóteses exatas das aproximações. Exija PCM, bitstream e estados equivalentes quando o candidato for exato. Exija uma avaliação de qualidade prevista no protocolo para aproximações.
- Trabalhe somente no laboratório. Preserve o SBC instalado, as bibliotecas globais, a configuração do host e a main até os testes e a autorização de integração aplicável.
- Antes de integrar, execute `git diff --check` e `python tools/check_merge_markers.py`. Valide o commit integrado em builds limpas e no CI das três plataformas, com revisão independente do mesmo commit.
- Antes de saturar a AWS, confira serviços, topologia, cgroups e outros ensaios. Use a toolchain privada no diretório de execução isolado.
- Ao concluir um experimento, atualize o registro, o backlog, as decisões e o relatório. Ganhos de kernel, de pipeline e de capacidade requerem métricas separadas.
