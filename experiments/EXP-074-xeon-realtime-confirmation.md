# EXP-074 · Confirmação de prazos no Xeon

## Método

Xeon 8259CL, um worker na CPU lógica 0, uso integral de CPU autorizado, execução com `nice 15`, temporizador nativo e serviços do SBC e do PostgreSQL ativos. Controle e Pulse Pairs Fused são os binários congelados do EXP-069. A carga é bidirecional PCMA em pacotes de 20 ms e voz LibriSpeech, fingerprint `28edc477244318f0`. Cada carga de triagem teve três pares de 5 s. A etapa seguinte confirmou seis cargas em três pares de 60 s por braço. Por repetição, a aprovação exige zero faltas, zero atrasos e até 85% de CPU no worker.

## Resultado

O candidato e o controle passaram as três triagens de 5 s em 160 e 320 chamadas. Nas 36 execuções de confirmação, a afinidade, o relógio e o fingerprint coincidiram. Os pacotes processados coincidiram com a contagem oferecida em cada execução. Em cada carga, controle e candidato tiveram o mesmo checksum de conteúdo. Nenhuma carga passou as três repetições em nenhum braço.

| Chamadas | CPU do controle | CPU do candidato | Atrasados no controle por execução | Atrasados no candidato por execução |
|---:|---:|---:|---:|---:|
| 40 | 12,63–13,55% | 12,29–13,47% | 16–742 | 0–358 |
| 80 | 23,09–23,94% | 22,13–23,43% | 1.054–7.028 | 408–1.302 |
| 160 | 43,73–44,43% | 41,68–42,97% | 2.100–20.180 | 2.206–20.932 |
| 240 | 62,91–63,28% | 61,12–62,82% | 7.424–17.074 | 24.022–79.344 |
| 300 | 77,63–78,95% | 75,42–77,11% | 21.366–51.374 | 29.670–119.780 |
| 320 | 83,76–84,42% | 80,36–80,93% | 72.532–159.908 | 53.280–125.364 |

O máximo em 40 chamadas chegou a 55,60 ms no controle e 50,26 ms no candidato, com CPU menor que 14%. No pico em 240 chamadas, o p99 de despertar foi 647 ms e o p99 de serviço arredondado foi 0,0 ms. As séries detectam tempo perdido antes do processamento. Elas não isolam o impacto da prioridade, de tarefas concorrentes ou do hipervisor.

## Decisão

A capacidade sustentável permanece indeterminada para o ambiente testado. A sensibilidade para 60%, 70%, 75%, 80%, 85%, 90% e 95% de CPU mantém nenhuma carga confirmada, pois cada carga falhou ao menos uma vez pelo critério de atraso. Qualquer teste de estabilidade de 30 minutos precisa de uma carga escolhida após reproduzir o problema com controle de prioridade e diagnóstico de jitter. [Dados brutos, com pacotes e latências por braço](evidence/exp-074-xeon-realtime.zip)
