# Auditoria Git da v0.6

A referência `origin/main` estava em `43ead9581f487b8ed8640849d7d36644a0a06978`. O GitHub retornou `1355a95bf3ca2ed3470ca1ac71a28937c39fec88` para `rnd/exp-067-decoder-synthesis-soa-avx2` após a busca explícita. A base comum é o commit da main v0.4.0, com zero commits exclusivos na main e 14 na branch de pesquisa. A integração ocorre em `codex/v06-integration`, em worktree separado. O ajuste pendente do validador de capacidade ficou no worktree da v0.4.

| Item | Existe na main? | Evidência e utilidade | Decisão |
|---|---|---|---|
| Documentação científica e plano | Parcialmente, em relatórios anteriores | O material novo identifica fontes, lacunas e ordem de trabalho | Importar os cinco documentos como histórico e conferir as alegações centrais com fontes primárias |
| EXP-067 | Ausente | Código C autônomo e sete pares de tempos publicados para EPYC 9V74 | Preservar o original em `research/prototypes/` e validar a integração em caminho experimental |
| EXP-068 | Ausente | Relatório de Phi densa com resultado negativo. Código e saídas brutas ausentes dos commits visíveis | Preservar a rejeição e o histórico. Buscar o artefato original se estiver disponível |
| Fixed-G1-RCM | Ausente como implementação | Projeto de teste para N=4 e estudo publicado | Pesquisar e implementar separadamente com avaliação de qualidade |
| Branch-and-bound exato | Máscara exata já usada no AVX2. Poda antes da avaliação ainda pendente | A proposta exige limite e desempate comprovados no domínio real do bcg729 | Formular os limites e revisar a prova antes do código |
| Scripts e testes | O laboratório já tem matriz, trace e executores | A branch traz o teste diferencial no protótipo. A auditoria do diff encontrou dez arquivos e nenhuma mudança nos scripts ou nos testes normais | Reaproveitar o runner e conservar o protótipo separado dos binários padrão |
| Dependências e licença | O pin GPLv3 já está documentado | Os commits exclusivos acrescentam notas de licenciamento e segurança. A compilação isolada usa libc e GCC ou Clang em x86 | Registrar o licenciamento duplo com a fonte upstream. Manter análise de segurança como requisito de integração RTP |

## Histórico recuperado

| Commits | Conteúdo |
|---|---|
| `713edfc`, `960bad5`, `9f172da` | Protótipo EXP-067, descrição e metadados da medição |
| `c27e7e5`, `f1deab9` | Auditoria científica e ajuste de links |
| `3bc96ac`, `9e7f445`, `17b6409` | Oportunidades, plano e resumo executivo |
| `60aa97e`, `456c861`, `1355a95` | Resultados consolidados, links e identificação do host |
| `fca5fed` | Relatório de rejeição do EXP-068 |
| `3d06282`, `58db081` | Licenciamento upstream e requisitos de segurança |

Os sete resultados finais do EXP-067 dão mediana pareada de 4,74× e intervalo observado de 3,73× a 5,15×. A faixa anterior de 4,8× a 5,3× é atribuída a um arnês preliminar cujo código e saída bruta não acompanham a branch. O arnês final usa GCC 14.2 em um EPYC 9V74, com transposições e teste aritmético local. Os tempos e os diagnósticos de sanitizadores estão registrados em texto. A reprodução e a validação com o decoder nativo são etapas independentes.

No EXP-068, 787–792 ns por matriz escalar e 1.015–1.025 ns por matriz AVX2 correspondem a aproximadamente 22–23% menos matrizes por segundo e 28–30% mais tempo por matriz. A hipótese de custo de extração e escrita dispersa permanece uma interpretação do relatório. A ausência do código impede revalidar essa atribuição.

A branch remota permanece em `1355a95` para preservar o histórico e os itens pendentes. A auditoria local identificou a necessidade de validar comprimentos e classes de quadros antes de qualquer teste RTP com entradas externas. O licenciamento do bcg729 para uma distribuição fechada também exige decisão própria. [Upstream bcg729](https://github.com/BelledonneCommunications/bcg729) · [Registro CVE](https://www.cve.org/CVERecord?id=CVE-2026-71980)
