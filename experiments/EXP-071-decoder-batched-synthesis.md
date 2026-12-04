# EXP-071 · Síntese em lote no decoder G.729 inteiro

O EXP-067 foi repetido no Ryzen 9 5950X com GCC 16.2, afinidade na CPU lógica 0, QPC e dez pares alternados de 50.000 subquadros. Todas as saídas da transposição são observáveis pelo compilador. O filtro com transposição acelerou **4,15×**, com variação de 4,08× a 4,32×. O oráculo modular conferiu PCM e histórico em 20.000 lotes reinicializados e 4.000 lotes contínuos de oito canais.

O protótipo no decoder inteiro agrupa até oito quadros de voz ativos. Cada subquadro passa por preparação, síntese e finalização. SID, comfort noise e perdas usam a entrada upstream. Os canais mantêm seu próprio contexto e os lotes parciais usam síntese escalar sem esperar completar a largura. A ablação escalar usa a mesma divisão em estágios. O armazenamento persistente de cada contexto continua AoS.

## Validação

- Em Windows GCC 16.2 LTO e Linux Clang 19 O3 instrumentado, o trace de 21.504 quadros deu o mesmo SHA-256 nas três builds. Cada variante em lote comparou PCM e os estados de síntese, excitação, LSP, ganho, pitch, filtros e atividade presentes no verificador, com caminhos de VAD e perdas e permutação de lanes. Foram 1.625 lotes completos em cada variante. A variante AVX2 executou o kernel em todos esses lotes.
- Os vetores Annex A no Windows passaram em comparação com bcg729 em 8.276 quadros de encode e 9.260 de decode, incluindo 61 perdas. O adaptador de decode exercita oito contextos separados com o mesmo fluxo oficial. A comparação com os resultados da ITU preservou as divergências já presentes no controle.
- Os 25.704 quadros licenciados em inglês e português passaram na comparação de bitstream e decodificação dos payloads da ITU com bcg729 e mantiveram a saída do decoder ITU para o bitstream produzido.
- No Linux, o microkernel passou ASan e UBSan com abortamento no primeiro erro. No trace completo, ASan terminou sem diagnóstico. UBSan em modo de recuperação registrou seis diagnósticos upstream idênticos nos três braços, no encoder. Os logs registram os pontos. O pipeline completo segue com pendências de UBSan.

## Throughput no Ryzen 5950X Windows

Um worker físico, 200 chamadas PCMA, LibriSpeech `28edc477244318f0`, flags portáteis LTO nos três braços, dez rodadas com ordem invertida a cada segunda rodada, 6 s medidos após 2 s de aquecimento. Em ambas as séries, 100% dos quadros de decoder nas variantes em lote entraram em lotes completos. Os binários medidos são os da primeira integração, antes da inclusão do verificador de estados e do contador de execução AVX2 no trace.

| Direção | bcg729 LTO (µs/quadro) | Lote escalar (µs/quadro) | Lote AVX2 (µs/quadro) | Economia AVX2 vs bcg729 (IC95%) | Throughput vs bcg729 |
|---|---:|---:|---:|---:|---:|
| Decoder | 2,489 | 2,492 | 2,315 | 7,16% [6,06%, 9,45%] | +7,05% |
| Bidirecional | 7,113 | 7,163 | 6,992 | 0,87% [−0,20%, 3,95%] | +1,40% |

O ganho de CPU contra o controle em lote escalar, que isola a troca do filtro, foi de 7,60% [6,67%, 10,11%] no decoder e 2,57% [1,31%, 4,54%] no bidirecional. Os intervalos são bootstrap pareados exploratórios. O primeiro ganho isolado de síntese e o ganho de pipeline medem escopos diferentes.

**Decisão** — O decoder ganhou na triagem com lotes cheios e flags portáteis. O efeito bidirecional frente ao bcg729 portátil está inconclusivo. Ainda faltam o contraste com o melhor Native+LTO na mesma campanha, lotes parciais sob pacing e o teste de SoA persistente. O código segue experimental. [Dados, configuração, compilação e logs](evidence/exp-071-decoder.zip)
