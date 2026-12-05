# Próximos experimentos

1. Medir C7 no Xeon e C4/C7 no Ryzen sob pacing. Confirmar capacidades somente após as três repetições sem atrasos ou perdas e a série de 30 minutos. [EXP-083](experiments/EXP-083-combined-exact-engine.md)
2. Investigar como a síntese parcial se comporta com jitter, perdas, novas chamadas e alterações de lanes. [EXP-090](experiments/EXP-090-partial-decoder-synthesis.md)
3. Avaliar novas larguras ou seleção adaptativa somente sob o protocolo perceptual. N=2, N=3 e N=4 reprovaram em fala limpa. [EXP-084](experiments/EXP-084-fixed-g1-rcm-width.md)
4. Medir oportunidades de poda por passagem inteira com incumbente global e testar o custo líquido da síntese de curto prazo em lote. [EXP-082](experiments/EXP-082-pulse-gram-positive.md) · [EXP-091](experiments/EXP-091-batched-postfilter-synthesis.md)
5. Repetir a medição de prazos no Xeon com checksum por chamada. Medir carga e ciclo de vida no RTPengine após a equivalência do piloto com revisão Debian comum. [EXP-087](experiments/EXP-087-xeon-scheduler-counters.md) · [EXP-086](experiments/EXP-086-rtpengine-debian-controls.md)

As frentes e critérios de saída estão no [backlog vivo](research/RND_BACKLOG.md).
