# EXP-089 · Ocupação dos lotes do decoder com pacing

O teste de geometria confere 24 chamadas de decode a 20 ms com lote máximo 8. Com chegadas alinhadas há três grupos de oito por quadro. Com fases de 1 ms escalonadas há 16 grupos de uma lane e quatro de duas. O gate compara o histograma realizado com o previsto quando todos os pacotes chegam à saída e confere separadamente os casos com perdas.

A triagem usa B1, C2, C6 e o histórico persistente com G.729 congelado, mesma CPU, ptime de 10, 20 e 30 ms e largura máxima de 1, 2, 4 e 8. Rode o grupo `decoder-occupancy` com `--occupancy-traffic staggered` e compare com `aligned`. Em cada rodada, os braços de uma geometria são adjacentes e a ordem é invertida nas rodadas pares. Registre pistas por lote, fração de quadros SIMD, CPU, cauda, violações e faltas.

A composição síncrona mede o limite de preenchimento. O escalonamento de fases é determinístico e opera sem atrasar pacotes para completar lotes. Variação de intervalo entre pacotes, rajadas, abertura e encerramento de sessões precisam de tráfego próprio antes de extrapolar para RTP real.
