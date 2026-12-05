# Fila de pesquisa

| Ordem | Hipótese | Estado | Evidência requerida |
|---|---|---|---|
| P0 | Recuperar integração e CI | Em validação | CI e revisão independente no commit candidato |
| P1 | Resíduo AVX2, EXP-081 | Triagem Xeon registrada | Ablação A/B/C/D, flags por host, trace exato e série longa |
| P2 | Fused/Indexed Target com pares, persistência e resíduo | Pendente | Matriz C1–C8 em cada arquitetura |
| P3 | Ocupação real de SoA | Pendente | Lotes parciais, pacing, latência de cauda, PCM e estados |
| P4 | Fixed-G1-RCM N=2/3/4 | N=4 medido | Candidatos visitados, interoperabilidade, ViSQOL e escuta por idioma e ruído |
| P5 | Amortizar poda exata | EXP-073 rejeitado por CPU | Prova exata e ganho líquido frente ao encoder local |
| P6 | Perfil completo do pós-filtro | Agregado medido | Estágios separados em corpus real |
| P6 | Síntese de curto prazo em lote, EXP-091 | Gate O3 no Ryzen passou | Contrastes pareados contra EXP-081 e B1 em decode e bidirecional |
| P7–P8 | Capacidade Ryzen e escalonamento Xeon | Sem capacidade confirmada | Repetições sem perdas ou atrasos e confirmação de 30 minutos |
| P9 | RTPengine isolado | Loopback concluído | Mesma revisão Debian e flags em todos os braços, pacing e carga |
| — | Prefixos Phi densos com extração por lane | Rejeitada | Retomar apenas com outra hipótese de armazenamento e artefatos reproduzíveis |
