# EXP-095 · Distribuição das fases entre workers

Na primeira repetição PCMA com 6.000 chamadas do EXP-088, B1 entregou 72 milhões de pacotes, com 489.822 atrasos e nenhuma perda. A CPU de cada worker ficou abaixo do teto. O P99 de fila foi 12,7 ms, o P99 antes do processamento dos grupos foi 12,3 ms e o P99 de serviço ficou na primeira faixa, inferior a 0,1 ms. O contador antes dos grupos inclui tanto despertar tardio quanto a fila deixada por fases anteriores. [EXP-088](EXP-088-ryzen-realtime-capacity.md)

O pacing escalonado atual divide as chamadas de cada worker em fases de 1 ms, com a mesma origem para todos os workers. A hipótese é que separar essas origens reduz a coincidência de despertares, competição por recursos compartilhados e atrasos de cauda. `--spread-worker-phases 1` acrescenta `floor(1000 × id/workers)` µs a todos os prazos desse worker. A janela de entrada e os limites de medição continuam em milissegundos inteiros, por isso esse deslocamento estritamente inferior a 1 ms mantém as mesmas admissões, frequências por chamada, agrupamentos e deadlines relativos ao ptime. O novo campo de cada worker registra a fase aplicada.

Compare o mesmo executável consigo mesmo usando `tools/measure_realtime_pair.py --worker-phase compare`. Comece com B1, 6.000 chamadas, 16 núcleos físicos, ptime de 20 ms, PCMA, três pares alternados e as mesmas janelas do EXP-088. Registre fila, P99/P999, perdas, atrasos, checksum e pico de CPU por worker. O contraste mantém a mesma política de timer e testa a distribuição de chegadas entre workers. Se houver ganho, repita com PCMU e com o candidato exato. Use `--worker-phase spread` para um contraste de codecs sob a mesma fase distribuída nos dois braços. Uma hipótese de escalonamento só passa o critério de capacidade após a confirmação de 30 minutos.

## Ablação PCMA no Ryzen

O mesmo binário B1 Native+LTO de `b08a79a`, compilado com MinGW GCC 16.2, executou três pares alternados de 120 s após 15 s de aquecimento. Os dois braços usaram 6.000 chamadas, a mesma voz licenciada e os mesmos 16 núcleos físicos. Cada execução esperava 72 milhões de pacotes. Os dois pares sem perdas tiveram checksums idênticos.

| Métrica | Fases coincidentes | Fases distribuídas |
|---|---:|---:|
| CPU média dos workers, mediana | 54,52% | 52,60% |
| CPU do worker mais ocupado, mediana | 57,83% | 54,59% |
| P99 de fila, mediana | 6,0 ms | 6,0 ms |
| P99 antes do grupo, mediana | 5,6 ms | 5,6 ms |
| P99,9 de latência, mediana | 27,6 ms | 25,7 ms |
| Pacotes atrasados por repetição | 161.906 / 89.512 / 134.368 | 128.192 / 121.346 / 122.016 |
| Pacotes faltantes por repetição | 0 / 0 / 0 | 0 / 0 / 636 |

A CPU média foi menor com fases distribuídas nos três pares. O P99,9 e os atrasos melhoraram em dois pares e pioraram no outro. No terceiro par, o braço distribuído entregou 636 pacotes a menos que o planejado. Todos os ensaios registraram atrasos, e nenhum braço avançou para a confirmação de 30 minutos. A evidência sustenta uma triagem de CPU e deixa o efeito sobre prazos inconclusivo. A próxima medição deve separar fases já atrasadas antes da espera dos retornos tardios e confirmar abaixo de 6.000 chamadas. [Métricas dos seis ensaios](evidence/exp-095-ryzen-phases.zip) · [EXP-103](EXP-103-wake-diagnostics.md)
