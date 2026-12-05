# Próximos experimentos

1. Medir C7 no Xeon e C4/C7 no Ryzen sob pacing. Confirmar capacidades somente após as três repetições sem atrasos ou perdas e a série de 30 minutos. [EXP-083](experiments/EXP-083-combined-exact-engine.md)
2. Investigar como a síntese parcial se comporta com jitter, perdas, novas chamadas e alterações de lanes. [EXP-090](experiments/EXP-090-partial-decoder-synthesis.md)
3. Pontuar N=2, N=3 e N=4 com ViSQOL e escuta por idioma e condição. Manter a busca aproximada fora dos braços exatos.
4. Medir oportunidades de poda por passagem inteira com incumbente global e certificar a síntese de curto prazo em lote. [EXP-082](experiments/EXP-082-pulse-gram-positive.md) · [EXP-085](experiments/EXP-085-postfilter-stage-profile.md)
5. Relacionar prazos, CPU, steal e throttling no Xeon. Reproduzir a mesma revisão Debian e os mesmos flags no piloto RTPengine antes do ensaio de carga.

As frentes e critérios de saída estão no [backlog vivo](research/RND_BACKLOG.md).
