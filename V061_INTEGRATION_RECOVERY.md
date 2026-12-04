# Recuperação da integração v0.6.1

A auditoria partiu de `origin/main=00c5770531b176eb097ec8484d738563690ec8bf`, merge de `7b8241d` e `3e2578f`. A árvore do primeiro pai coincide com `c6aee2b`. A comparação com o merge mostrou cinco arquivos com quinze linhas de marcadores e nenhuma entrada não resolvida no índice. A recuperação foi preparada em `codex/v061-integration-recovery`, preservando os demais worktrees.

| Arquivo | Resolução |
|---|---|
| `cmake/ResearchMatrix.cmake` | Conserva `LAB_RESEARCH_PULSE_BOUNDS_COUNT` nos targets de codec e Annex A quando solicitado. A configuração padrão de desempenho desativa os contadores. |
| `experiments/EXP-073-exact-pulse-row-bounds.md` | Conserva a prova, os limites e os resultados de poda de 22,07% em português e 25,14% em inglês, com regressão de CPU em ambos os hosts. |
| `native/pulse_pairs_avx2.h` | Preserva os contadores instrumentados e a seleção estrita com a ordem de desempate da referência. |
| `tools/measure_research.py` | Preserva os contrastes de pitch, decoder e poda com seus controles pareados. |
| `tools/prepare.py` | Restabelece a preparação dos patches e o comportamento modular nas famílias selecionadas. |

Os cinco arquivos corrigidos coincidem byte a byte com `c6aee2b`. Os demais arquivos de implementação coincidem com a árvore auditada. O novo gate de CI procura marcadores no texto rastreado, permite títulos sublinhados em Markdown e bloqueia a execução das três plataformas quando encontra um conflito.

## Validação funcional

| Ambiente | Build limpa O3 | Métricas, backend e exportação | ASan e UBSan estritos |
|---|---|---|---|
| Windows MinGW GCC | 11 famílias conferidas | Métricas nativas e 10 testes Python passaram, com loopback autorizado | Kernels instrumentados em Linux |
| Debian 13 GCC | 11 famílias conferidas | Métricas nativas e 10 testes Python passaram | LPC em pares e resíduo AVX2 passaram |
| Debian 13 Clang | 11 famílias conferidas | Métricas nativas e 10 testes Python passaram | LPC em pares e resíduo AVX2 passaram |

A matriz cobre solução escalar, caminhos AVX2 e fallback dos lotes incompletos, busca de pulsos, casos de ponto fixo e equivalência de PCM, bitstream e estados monitorados. Fixed-G1-RCM roda a caracterização de aproximação separadamente. Os kernels instrumentados conferiram 20.000 subquadros com estado reiniciado e 4.000 contínuos no LPC, além de 10.000 subquadros de resíduo com entradas de faixa completa. O snapshot de fontes usado nos dois builds Linux tem SHA-256 `b04cb8a7937349c9dabe5b7650e758c1aa3868eca93e8c812e2ecbfc793ece10`.

### Aritmética indefinida no encoder upstream

| Diagnóstico UBSan | Classe e semântica esperada |
|---|---|
| `adaptativeCodebookSearch.c:70` | Overflow assinado na acumulação Q12 de 32 bits. A correção experimental representa a soma módulo 2³². |
| `vad.c:190` | Deslocamento à esquerda de escala de autocorrelação negativa. A correção usa bits sem sinal para representar a escala. |
| `vad.c:206` | Deslocamento à esquerda de valor negativo no segundo ramo de escala do VAD. Aplica a mesma operação modular. |
| `vad.c:201` | Overflow assinado na acumulação Q14 do VAD. A correção explicita a soma módulo 2³². |
| `dtx.c:162` | Deslocamento à esquerda de valor negativo na atualização DTX. A correção aplica a escala por representação sem sinal. |
| `gainQuantization.c:149` | Deslocamento à esquerda de acumulador negativo em 64 bits. A correção representa o deslocamento módulo 2⁶⁴. |

Os seis diagnósticos são UB de aritmética C, com mensagens de UBSan sobre overflow ou deslocamento. O EXP-047 corrige esses pontos no fixed-wrap e mantém B0 em bcg729 upstream. Nesta recuperação, a validação Clang O3 com UBSan fatal reproduziu o trace completo de fixed-wrap e bounded. Os diagnósticos existentes impedem usar UBSan estrito no pipeline B0 completo. Os gates de kernel mantêm ASan e UBSan habilitados e interrompem no primeiro diagnóstico. [EXP-047](experiments/EXP-047.md)

## Identidade e integração

O laboratório de execução continua na versão 0.4.0, com esquema 3 de métricas. A v0.6.1 identifica o ciclo de pesquisa e recuperação. A tag publicada `v0.4.0` continua na sua referência histórica. Os experimentos mantêm seus commits de implementação e os manifestos das fontes e binários medidos.

A revisão independente e os quatro jobs do GitHub Actions aprovaram `b3ee1136c2059a31e92ccf0cc7890623fd863605`. A main foi publicada por fast-forward de `00c5770` para esse SHA. [Execução do CI](https://github.com/rafaelvalquer/Luminor_Transcoding_Lab/actions/runs/47404575190)
