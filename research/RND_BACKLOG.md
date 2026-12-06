# Fila de pesquisa

| Ordem | Hipótese | Estado | Evidência requerida |
|---|---|---|---|
| P0 | Recuperar integração e CI | Publicado em `b3ee113` | CI e revisão independente do mesmo SHA aprovados |
| P1 | Resíduo AVX2, EXP-081 | Ablação nos dois hosts e confirmação Xeon | Prazos sob pacing |
| P1 | Interpolação do codebook adaptativo, EXP-102 | Oráculo e traces no CI e revisão matemática aprovados | Equivalência com voz e comparação pareada contra fixed-wrap e B1 |
| P2 | Fused/Indexed Target com pares, persistência e resíduo | Matriz C1–C8 medida, C7 e C8 confirmados no Xeon | Confirmar Ryzen e medir capacidade dos melhores braços |
| P3 | Ocupação real de SoA | Chegadas fixas, alinhadas e escalonadas medidas | Jitter por pacote, perdas e ciclo de vida em RTP real |
| P4 | Fixed-G1-RCM N=2/3/4/5 | As quatro larguras passaram na interoperabilidade e reprovaram na margem ViSQOL em fala limpa. [EXP-084](../experiments/EXP-084-fixed-g1-rcm-width.md) · [EXP-096](../experiments/EXP-096-fixed-g1-rcm-n5.md) | Medir CPU e fallback. A hipótese adaptativa requer partições por locutor e corpus ampliado |
| P5 | Amortizar poda exata | EXP-073 e EXP-082 ficaram atrás de Fused. EXP-092 encontrou baixa incidência em voz real | Retomar com um piso de energia mais seletivo e evidência de cobertura |
| P6 | Pós-filtro completo | Oito fases medidas em EN, PT e ruído | Testar síntese de curto prazo em lote contra o pipeline inteiro |
| P6 | Síntese de curto prazo em lote, EXP-091 | Gate O3/Native+LTO e voz passaram. Triagem contra EXP-081 positiva | No Xeon, 4,82% contra B1 no bidirecional. Composição com encoder, Ryzen B1 direto e pacing |
| P6 | Composição parcial EXP-094 e recorrência AGC EXP-097 | Curto prazo parcial confirmado no Xeon no EXP-101. AGC medido no EXP-100 | Pacing e contraste direto no Ryzen |
| P7–P8 | Capacidade Ryzen e escalonamento Xeon | Xeon com voz falhou entre 20 e 80 chamadas apesar de CPU abaixo de 25%. A triagem Ryzen PCMA e PCMU falhou entre 6.000 e 10.000 chamadas | Investigar fases no EXP-095, buscar o primeiro ponto sem perdas ou atrasos e confirmar por 30 minutos |
| P7 | Distribuir fases, EXP-095 | Três pares PCMA com CPU menor e prazos inconclusivos | Diagnosticar a origem dos atrasos no EXP-103 e repetir sob carga menor |
| P7 | Diagnosticar atraso da espera, EXP-103 | Atraso maior na cauda de fases já devidas. Sobrecusto inconclusivo | Isolar preempção e fila anterior, repetir em cargas menores e confirmar prazos. [Resultados](../experiments/EXP-103-wake-diagnostics.md) |
| P9 | RTPengine isolado | Pilotos de loopback [RTP](../experiments/EXP-086-rtpengine-debian-controls.md) e [SRTP](../experiments/EXP-104-rtpengine-sdes.md) | Medir carga sustentada e avaliar integração do decoder em lote |
| P10 | PGO portátil para bcg729, EXP-099 | Controle e gate GCC Linux implementados | Confirmar o CI e medir O3, LTO, PGO portátil e Native+PGO com avaliação independente do treinamento |
| — | Prefixos Phi densos com extração por lane | Rejeitada | Retomar apenas com outra hipótese de armazenamento e artefatos reproduzíveis |
