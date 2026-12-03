# Overhead estrutural do Scalar Candidate

O patch gerado para o candidato introduz seleção por flags TLS em três buscas. A seleção determina se os produtos escalares são calculados pelo código bcg729 existente ou por primitivas AVX2. O Scalar executa as três rotas escalares com as flags dinâmicas em zero. Cada variante estática converte essas decisões em constantes de compilação. A ordem das buscas, desempates e aritmética das rotas selecionadas foram preservadas.

| Unidade | Seleção dinâmica | Scalar Static | Pitch Static | Combined Static |
| --- | --- | --- | --- | --- |
| `findOpenLoopPitchDelay.c` | TLS, `luminor_pitch_dot` | Escalar | `luminor_pitch_dot` | `luminor_pitch_dot` |
| `fixedCodebookSearch.c` | TLS, `luminor_dot32` | Escalar | Escalar | `luminor_dot32` |
| `adaptativeCodebookSearch.c` | TLS, `luminor_q12_dot` | Escalar | Escalar | `luminor_q12_dot` |

O `nm -u` dos três objetos O3 do candidato dinâmico no WinLibs GCC 16.2.0 mostrou referências a `__emutls_v.luminor_flags_value` e a uma primitiva SIMD em cada objeto. Nos três alvos estáticos, nenhum objeto apresentou a referência TLS. Os únicos símbolos das primitivas foram os correspondentes à coluna do alvo. `objdump -dr` mostra a consulta TLS seguida de `testb $0x1` e `jne` na função `getCorrelation` do candidato dinâmico. O código restante do encoder candidato continua usando a estrutura opcional de LPC pré-calculado e uma interface de batching. Essa estrutura permanece como hipótese independente para a diferença entre Scalar Static e B0.

O trace completo confirmou equivalência byte a byte de Scalar, Pitch e Combined Static O3 com o bcg729 original em 21.504 frames por alvo. Uma comparação entre builds O3 do candidato dinâmico e dos três estáticos pode medir quanto do custo foi removido. Mantenha corpus, afinidade, workers, ptime, direção e modo iguais nos pares. Use o backend `scalar` para Scalar Static, `avx2-pitch` para Pitch Static e `avx2-combined` para Combined Static.
