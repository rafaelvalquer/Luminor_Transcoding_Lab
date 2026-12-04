# EXP-077 · Prioridade e temporizador no jitter do Xeon

No mesmo Xeon do EXP-074, executamos 18 observações de 20 s após 5 s de aquecimento. A carga foi de 40 chamadas na CPU lógica 0 com os mesmos binários e WAV verificados. Comparamos temporizador nativo nas prioridades padrão e reduzida e temporizador adaptativo na prioridade padrão. A ordem dos braços e das políticas foi invertida na segunda rodada.

| Temporizador e prioridade | Controle, aprovação | Fused, aprovação | CPU mediana controle / Fused | Pior latência controle / Fused |
|---|---:|---:|---:|---:|
| Nativo, `nice 15` | 2/3 | 2/3 | 13,16% / 12,95% | 41,99 / 67,41 ms |
| Nativo, `nice 0` | 3/3 | 2/3 | 12,33% / 12,00% | 4,38 / 24,22 ms |
| Adaptativo, `nice 0` | 3/3 | 2/3 | 14,23% / 14,20% | 3,34 / 36,37 ms |

Os 80.000 pacotes de cada observação foram entregues com o mesmo checksum, e todos os workers permaneceram na CPU solicitada. A CPU perdida em `steal` variou de 0,02% a 4,79% na vCPU entre observações. O pior atraso ocorreu em uma das janelas com maior `steal`. As políticas e os processos concorrentes não foram randomizados pelo hipervisor. Os dados oferecem um indício sobre a origem do atraso e não estimam seu efeito causal.

Nesta amostra, a espera adaptativa elevou o custo de CPU frente ao temporizador nativo na mesma prioridade e não aumentou o número de aprovações. A série na CPU lógica 1 testa uma carga menor e duração de 60 s por braço. [Resultados por repetição](evidence/exp-077-xeon-jitter.zip)
