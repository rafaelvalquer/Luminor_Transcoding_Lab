# EXP-090 · Síntese AVX2 com lotes parciais

No EXP-089, a geometria de 200 chamadas escalonadas e ptime de 30 ms gera grupos de seis ou sete canais. O candidato `postfilter-residual-avx2-partial` testa a síntese em pares em grupos de quatro a sete sem esperar novas chegadas. O braço de oito lanes continua disponível. Grupos de uma a três chamadas e CPUs sem AVX2 usam o caminho escalar.

Cada par de multiplicações AVX2 agrega taps do mesmo canal. As pistas de preenchimento recebem excitação, coeficientes e histórico zero. Nenhuma pista de preenchimento lê um contexto ou produz saída. Cada contexto ativo conserva o histórico AoS canônico. Um lote parcial invalida a reutilização de um eventual cache do chamador.

O gate registra lotes AVX2 totais e parciais efetivamente executados no trace exato. Compare com `postfilter-residual-avx2-pairs` na mesma compilação. O teste de 120 chamadas a 20 ms com fases escalonadas prevê grupos de seis lanes. Use `--occupancy-partial` no runner para medir a fração de quadros SIMD em lotes com ocupação real. Registre CPU, P99, P999 e prazos por geometria. O custo de zerar as pistas ociosas faz parte do contraste.

Builds e medições da variante continuam pendentes.
