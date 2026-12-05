# EXP-084 · Larguras da busca aproximada Fixed-G1-RCM

O EXP-084 parte de `d1b2a1c`. A grade mantém o melhor singleton global por `d²/Φii` fixo, com empate pela menor posição. Preserva as quatro pistas lógicas, o wrap nas somas e a primeira combinação visitada em caso de empate. Cada variante conserva os primeiros N singletons de cada uma das outras três pistas. Se alguma diagonal ou energia de um candidato visitado for nula ou negativa, o subquadro volta à busca de bcg729. A interface da aproximação conserva os índices de saída até haver um vencedor válido.

| Família | N | Cruzamentos completos em um subquadro sem fallback | Redução frente a N=4 |
|---|---:|---:|---:|
| `fixed-g1-rcm-n2` | 2 | 8 | 87,5% |
| `fixed-g1-rcm-n3` | 3 | 27 | 57,8% |
| `fixed-g1-rcm` | 4 | 64 | Referência da grade |

Os conjuntos são aninhados antes do filtro de energia, pois dividem o mesmo pivô e a mesma ordenação. A contagem N³ cobre avaliações completas de quatro pulsos. Todos os braços ainda leem 40 singletons e calculam Φ, e o fallback acrescenta a busca original. Uma energia inválida fora de um conjunto menor também pode fazer com que apenas a versão mais larga use a busca original. Por isso a redução de candidatos representa trabalho do laço interno, sem estimar ganho de CPU ou qualidade. O oráculo usa varreduras independentes para classificar cada pista e recompõe cada folha a partir dos dez termos matriciais. A grade inclui 4.096 subquadros por largura, empates, wrap, energias degeneradas e casos dirigidos de escolha e fallback diferentes entre larguras.

## Protocolo reproduzível

- Build com a mesma revisão e flags por contraste, mantendo `fixed-g1-rcm` com `LUM_FIXED_G1_RCM=1` e N=4 por padrão. Use `tools/compiler_matrix.py --characterize-approximate` com as três famílias e o controle bcg729 da mesma variante. Compare com B1 selecionado para o host. Use `tools/measure_research.py compiler --characterize-approximate --decode-input <corpus.g729>` com os três braços, o controle e o mesmo WAV, fingerprint, afinidade e janela. Registre a economia pareada também em relação a N=4. A grade de triagem usa `--repeat 10 --seconds 5 --warmup 2 --matrix-workers 1 --seed 174 --wav-spread`, em execuções separadas para `encode` e `both`.
- Interoperabilidade com `tools/itu_annex_a.py` e `tools/voice_interop.py`. Informe primeiro o adaptador do controle e depois N2, N3 e N4, cada qual marcado explicitamente com `--approximate-encoder`. Registre divergências de encode, PCM de decode com os vetores oficiais e decodificação pelo ITU dos payloads produzidos.
- Fala licenciada, mesmo conjunto congelado em inglês e português do [EXP-072](EXP-072-fixed-g1-rcm-n4.md). O manifesto `quality/source-manifest.json` dentro de [exp-072-fixed-g1-rcm.zip](evidence/exp-072-fixed-g1-rcm.zip) fixa 24 clipes, 12 locutores ingleses e 10 portugueses, com hashes, caminhos relativos e CC BY 4.0. O SHA-256 do manifesto é `c4720462fde83f5e8c2df9c7a45f5da56ab4a7b3076eb7b5af084b2d11c81225`.
- Para cada largura, execute `tools/voice_perceptual.py render --manifest <source-manifest.json> --ffmpeg <ffmpeg> --baseline <adaptador-b1> --candidate <adaptador-n> --seed 61721 --output <renders-n>`. O mesmo decoder B1 reconstrói os payloads de cada encoder. O harness conserva o SNR e o clipping da condição gaussiana de 20 dB, os hashes dos binários e o original limpo como referência em ambas as condições. Use o mesmo FFmpeg e o mesmo modelo em toda a grade. [LibriSpeech](https://www.openslr.org/12/) · [Multilingual LibriSpeech](https://www.openslr.org/94/)
- Execute `tools/voice_perceptual.py score --renders <renders-n/render.json> --visqol <visqol> --model <modelo-de-fala> --output <scores-n>`. O ViSQOL v3.3.3 funciona em modo de fala a 16 kHz após a mesma reamostragem para todos os braços. A unidade do bootstrap é o locutor e a análise é separada por idioma e condição. Cada célula requer dez locutores e limite unilateral de 95% para a média pareada maior ou igual a −0,10 MOS-LQO. Registre clips com delta inferior a −0,30. As três triagens são exploratórias. Para uma eventual promoção, faça escuta controlada além da interoperabilidade. [ViSQOL v3.3.3](https://github.com/google/visqol/releases/tag/v3.3.3)

## Validação executável no Ryzen

A build limpa `0648f70` em MinGW GCC 16.2 com LTO portátil completou o oráculo independente em 4.096 subquadros por largura e nos casos dirigidos. O trace de 21.504 quadros conservou a contagem por tipo em todos os braços. A caracterização contra o upstream registrou as diferenças abaixo.

| Largura | Quadros com payload diferente | Quadros com PCM diferente |
|---|---:|---:|
| N=2 | 12.974 | 15.256 |
| N=3 | 12.738 | 14.969 |
| N=4 | 12.598 | 14.806 |

[Manifesto e logs da validação executável](evidence/exp-084-width-gate.zip)

## Interoperabilidade

O controle foi bcg729 com LTO portátil, identificado como `b1` nos relatórios. Nos 9.260 quadros oficiais de decode, o PCM de cada braço coincidiu com o controle. Nos 8.276 quadros oficiais de encode, a diferença de payload caracterizou cada aproximação.

| Largura | Payloads diferentes no Annex A, entre 8.276 | Payloads diferentes na voz, entre 32.568 |
|---|---:|---:|
| N=2 | 8.020 | 32.372 |
| N=3 | 7.954 | 32.308 |
| N=4 | 7.908 | 32.243 |

O ITU decodificou todos os payloads de voz produzidos pelas três larguras, e os decoders de laboratório reproduziram o PCM do controle ao receber payloads ITU. O conjunto soma 7.209 quadros em inglês, 18.495 em português e 6.864 dos seis trechos adicionais de português brasileiro do FLEURS. A seleção FLEURS foi congelada com revisão, licença CC BY 4.0 e hashes conferidos no relatório de interoperabilidade. Por falta de identificadores de locutor, ela ficou fora da análise perceptual primária. [Seleção FLEURS pt-BR](../datasets/fleurs-pt-br-sample.json)

## Triagem perceptual

O controle de todas as renderizações foi o mesmo bcg729 LTO portátil usado na interoperabilidade. Os hashes confirmam o mesmo FFmpeg, o mesmo executável e modelo ViSQOL e os mesmos originais e resultados do controle nos três braços. Cada largura foi avaliada sobre 24 clipes e 28.914 quadros por condição. O SNR ficou a menos de 0,001 dB de 20 dB, com zero amostras clipadas.

A tabela traz a média pareada por locutor e, entre colchetes, seu limite inferior unilateral de 95%. Valores são diferenças em MOS-LQO frente ao controle. O limite deve ser maior ou igual a −0,10 em todas as células.

| Largura | Inglês limpo, 12 locutores | Português limpo, 10 locutores | Inglês com ruído de 20 dB | Português com ruído de 20 dB |
|---|---:|---:|---:|---:|
| N=2 | −0,379 [−0,479] | −0,395 [−0,450] | −0,032 [−0,074] | −0,024 [−0,059] |
| N=3 | −0,216 [−0,276] | −0,249 [−0,306] | −0,013 [−0,052] | +0,003 [−0,051] |
| N=4 | −0,122 [−0,169] | −0,160 [−0,206] | +0,001 [−0,036] | +0,004 [−0,037] |

Todas as larguras reprovaram nas duas condições limpas. Nas condições com ruído, os limites passaram pela margem. Na fala limpa, os clipes com delta menor que −0,30 foram 6 em inglês e 8 em português para N=2, 3 em cada idioma para N=3 e zero para N=4. A diferença entre condições é um resultado do modelo empregado no protocolo. A avaliação de escuta permanece sem coleta.

**Decisão.** N=2, N=3 e N=4 permanecem experimentais e estão descartados para promoção sob o protocolo atual. A interoperabilidade foi estabelecida para o conjunto ensaiado. CPU e frequência de fallback em voz real seguem sem medições para a grade. O arquivo de evidências contém os manifestos, CSVs e logs ViSQOL, Annex A e interoperabilidade. [Evidências perceptuais e de interoperabilidade](evidence/exp-084-perceptual-gate.zip)
