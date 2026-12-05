# EXP-093 · Compilação GCC e pós-filtro com voz no Xeon

O Xeon Platinum 8259CL manteve LTO portátil como B1 em encode e no bidirecional. Native+PGO teve a menor mediana de CPU entre os controles bcg729 em decode. Em LTO portátil, a síntese de curto prazo do EXP-091 economizou CPU nas duas cargas que executam o decoder.

## Método

O snapshot `7c4bf45` usou GCC 14.2 da toolchain privada, 200 chamadas PCMA, ptime de 20 ms, um worker fixado na CPU lógica 0 e prioridade reduzida. Cada direção teve dez rodadas por braço, 5 s de throughput após 2 s de aquecimento e ordem invertida nas rodadas pares. Os serviços do SBC e PostgreSQL permaneceram ativos. O WAV LibriSpeech EN de avaliação tem SHA-256 `6496142efe7cbdbc434539a6e7454993a8294f951a1649ed7c36f13aadf7b7dc`. O treino usou voz MLS PT `d31eb1ed8b61e90204feef2887701205a8fe1c1f4d2c6b62a46d006335d98cfb`, ruído, silêncio e sintético. O perfil de cada braço foi gerado e consumido no mesmo diretório, com falha de build em perfil ausente ou incompatível.

A execução bidirecional preservou as oito rodadas completas antes de uma interrupção da sessão e completou as rodadas 9 e 10 com o mesmo snapshot, WAV, binários e colocação. O resumo combinado conferiu os hashes e a sequência de rodadas. A tentativa intermediária, encerrada após o primeiro braço da rodada 9, está arquivada como evidência da interrupção e foi excluída dos contrastes.

As 12 builds passaram no trace de 21.504 quadros. A comparação adicional das duas builds PGO com B0 conferiu os 41.438.208 bytes de estado em cada uma. O gate das builds batched conferiu também os estados e a execução AVX2. O arquivo publicado preserva os valores por ensaio, os hashes, o manifesto de validação e o resumo recalculado. Os logs originais com identificadores do host ficam no laboratório. [Evidência por ensaio](evidence/exp-093-xeon-voice-pgo.zip)

## Controles bcg729

| Build | Encode, µs/quadro | Decode, µs/quadro | Bidirecional, µs/quadro | Bidirecional, quadros/s |
|---|---:|---:|---:|---:|
| O3, B0 | 20,515 | 4,431 | 12,583 | 79.461 |
| Native | 21,929 | 4,537 | 13,349 | 74.900 |
| LTO portátil | 19,765 | 4,455 | 12,220 | 81.822 |
| Native+LTO | 21,030 | 4,549 | 12,911 | 77.437 |
| Native+PGO | 21,876 | 4,376 | 13,301 | 75.171 |
| Native+LTO+PGO | 21,826 | 4,445 | 13,309 | 75.127 |

Native+PGO economizou 1,76% de CPU em decode frente a LTO portátil [1,65%, 1,99%]. LTO portátil economizou 2,90% no bidirecional frente a O3 [2,76%, 3,08%]. Os intervalos são bootstrap exploratórios de 95%. Os braços `pgo` e `pgo-lto` desta matriz incluem `-march=native`. O efeito do PGO com ISA portátil exige um controle próprio.

## Síntese de curto prazo com LTO portátil

| Direção | CPU mediana, µs/quadro | Vazão mediana, quadros/s | Economia vs resíduo + pares | Economia vs melhor bcg729 da direção |
|---|---:|---:|---:|---:|
| Decode | 3,406 | 293.552 | 10,92% [5,66%, 11,19%] | 22,12% [17,73%, 22,23%] |
| Bidirecional | 11,650 | 85.823 | 1,91% [1,51%, 4,80%] | 4,82% [4,65%, 4,94%] |

No bidirecional, a mesma composição economizou 12,58% de CPU frente a Native+LTO+PGO [12,40%, 12,75%]. O contraste contra o braço em pares usa flags idênticas. O contraste contra o melhor bcg729 em decode compara o candidato LTO portátil com Native+PGO e mede o efeito conjunto. A composição com Fused e a ocupação de lotes parciais têm ablação própria no [EXP-094](EXP-094-partial-postfilter-synthesis.md).
