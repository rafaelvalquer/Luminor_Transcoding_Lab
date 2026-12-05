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

## Andamento

A build limpa `0648f70` em MinGW GCC 16.2 com LTO portátil completou o oráculo independente em 4.096 subquadros por largura e nos casos dirigidos. O trace de 21.504 quadros conservou a contagem por tipo em todos os braços. A caracterização contra o upstream registrou as diferenças abaixo.

| Largura | Quadros com payload diferente | Quadros com PCM diferente |
|---|---:|---:|
| N=2 | 12.974 | 15.256 |
| N=3 | 12.738 | 14.969 |
| N=4 | 12.598 | 14.806 |

Frequência de fallback em voz real, interoperabilidade de N2/N3, CPU, ViSQOL e escuta permanecem pendentes. Os três braços seguem aproximados. [Manifesto e logs da triagem](evidence/exp-084-width-gate.zip)
