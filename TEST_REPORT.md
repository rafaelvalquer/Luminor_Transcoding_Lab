# Luminor Transcoding Lab v0.2.0 — Evidências de validação

## Ambiente e limites

Linux x86-64, GCC/G++, CMake/Ninja, Python 3. O acesso ao archive oficial bcg729 via codeload falhou por DNS neste ambiente. A árvore original da v0.1 pode ser reutilizada no Windows pelo migrador. As assinaturas e padrões dos novos patches/profiling foram conferidos contra a fonte pública do commit bcg729 fixado. Não foi compilado o bcg729 completo localmente, nem executado o pacote em Windows. Não há garantia de performance do codec; a validação real de cada backend ocorre durante o setup Windows. Não houve alteração no repositório Luminor SBC.

| Teste | Resultado |
|---|---|
| CMake + Ninja em Release, `LAB_KERNEL_ONLY=ON` | Aprovado |
| `simd_exact` (150 sequências LPC, tamanhos de lote 1–16, extremos; 1.000 sequências dot/pitch/Q12, tamanhos 1–80) | Aprovado |
| Sintaxe C++ runner baseline/candidate/profile com declarações da API bcg729 | Aprovado |
| Executor nativo: teste isolado do scheduler com stub temporário, ptime 20/30, chegada alinhada/escalonada, dois workers, warm-up | Aprovado: 0 faltas e 0 atrasos nos quatro casos leves |
| Executor instrumentado com stub: perfis e histograma para lote incompleto | Aprovado |
| Testes Python (`unittest`, 8 casos: validação, HTTP, catálogo, resolução, rotação, cancelamento/continuidade, CSV/XLSX) | Aprovados |
| Sintaxe JS (`node --check`) e Python (`py_compile`) | Aprovada |
| XLSX aberto por openpyxl, valores numéricos e aba Profiling conferidos | Aprovado |
| Codec completo, validação bit-exact integrada, Windows/WinLibs, PGO e benchmark end-to-end | Pendente de teste local com upstream real |

O stub foi utilizado exclusivamente para validar o fluxo de execução/contagem; não produz G.729 e não acompanha o pacote. Não são usados resultados de performance do stub.

## Microbenchmark LPC local

13 lags / 240 amostras, valores reais medidos no kernel isolado Linux, ns por canal (mediana de cinco repetições). Não é transcoding completo. A variante MC fast mostrou regressão; foi mantida para comparação, não recomendada como vencedora.

| Variante | ns/canal |
|---|---:|
| scalar | 557.09 |
| single | 314.42 |
| mc4 | 556.26 |
| mc8 | 308.57 |
| mc16 | 305.34 |
| single-fast | 257.19 |
| mc4-fast | 891.10 |
| mc8-fast | 396.62 |
| mc16-fast | 421.32 |

As medições na máquina Windows podem ser diferentes.
