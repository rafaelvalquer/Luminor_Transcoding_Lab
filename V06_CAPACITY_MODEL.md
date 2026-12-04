# Modelo de capacidade

Uma chamada bidirecional sem VAD produz 100 quadros de encoder e 100 de decoder por segundo. Dividir quadros/s por 200 dá chamadas equivalentes de throughput. A projeção de carga computacional é `N × U × E × 1.000.000 / (200 × T)`, para `N` núcleos físicos, orçamento `U`, eficiência multicore medida `E` e custo `T` em µs por quadro.

Se a síntese representa fração `f` da CPU do pipeline e acelera por fator `S`, o teto ideal de economia de CPU é `f × (1 - 1/S)` antes do custo adicional de preparo. Para `S=4,742`, economizar 10% exige que a síntese ocupe pelo menos 12,67% do pipeline original. Essa relação é uma projeção e depende de perfil compatível.

Conserve separadas a capacidade equivalente, a sustentável medida pelo laboratório, a observada em RTP real e a homologada no SBC. A decisão sustentável usa zero faltas, zero atrasos, integridade e orçamento por worker. A partir de 85%, derive sensibilidade nas faixas 60%, 70%, 75%, 80%, 90% e 95% usando os mesmos resultados quando a única mudança for o limite de aprovação.

A primeira rampa de confirmação no Xeon testou de 40 a 320 chamadas e terminou sem carga aprovada nas três repetições por braço. O diagnóstico de p99 separou serviço do atraso de despertar. A sensibilidade de CPU preservou o resultado, e a projeção por throughput continua sendo uma medida de potencial computacional. [EXP-074](experiments/EXP-074-xeon-realtime-confirmation.md)
