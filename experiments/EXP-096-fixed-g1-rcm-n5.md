# EXP-096 · Busca aproximada Fixed-G1-RCM N=5

A família `fixed-g1-rcm-n5` conserva os cinco melhores singletons nas três pistas livres. O pivô global, a ordenação por razão inteira, os desempates, a aritmética modular e o fallback para bcg729 seguem o EXP-084. A largura chega a 125 combinações completas por subquadro sem fallback, frente a 64 no N=4. A expansão representa 61 combinações, ou 95,31% a mais no laço interno. Todas as larguras calculam a mesma matriz Φ e examinam os mesmos 40 singletons. O nome `fixed-g1-rcm` continua selecionando N=4. [Grade anterior](EXP-084-fixed-g1-rcm-width.md)

O N=5 pode acessar um candidato melhor segundo o objetivo de busca. Uma folha adicional também pode produzir energia nula ou negativa e acionar o fallback, mesmo quando N=4 termina normalmente. A hipótese requer medir a frequência de fallback, CPU de encode e bidirecional, interoperabilidade e qualidade de fala. A comparação de qualidade usa a referência bcg729 B1 e os critérios do EXP-084 para inglês e português, com fala limpa e ruído de 20 dB. A não inferioridade exige limite inferior unilateral de 95% maior ou igual a −0,10 MOS-LQO em cada condição. Registre também os clipes com delta inferior a −0,30. Qualquer promoção exige escuta controlada.

## Gate da implementação

O oráculo usa varreduras completas por pista para ordenar os singletons e recompõe os dez termos de Φ de cada folha com intermediários de 64 bits. O teste cobre N=2, N=3, N=4 e N=5 em 4.096 subquadros por largura. Os casos dirigidos incluem um quinto singleton que vence o candidato selecionado por N=4 e uma quinta posição com energia degenerada que causa fallback apenas em N=5. Cada família está no gate do GCC e Clang no Linux e MinGW no Windows. O gate caracteriza diferenças de encode e confere os tipos e as quantidades de quadros conforme o protocolo das aproximações.

## Política adaptativa para investigação separada

Uma opção é usar a menor margem relativa entre o quarto e o quinto singleton nas pistas livres. Para uma pista, a margem é `1 − r5/r4` quando `r4 > 0`, com `r = d²/Φii`. Se ambas as razões forem zero, a margem é zero. Um limiar próximo de zero expande somente subquadros com margem pequena. Esse sinal é heurístico, pois os termos cruzados podem alterar a vantagem na busca de quatro pulsos. Na expansão, a implementação poderia avaliar somente as 61 folhas adicionais e resolver empates segundo a ordem lexicográfica da grade completa de N=5. Uma energia inválida em qualquer folha visitada preservaria o fallback da largura escolhida.

Divida por locutor, com partições separadas em cada idioma e o mesmo agrupamento nas condições limpa e ruidosa. Congele os candidatos a limiar, a semente, a alocação e a referência antes de avaliar. Escolha na partição de desenvolvimento o limiar de menor custo entre os que atingirem a margem de qualidade e a interoperabilidade. Congele o limiar e avalie uma vez no conjunto de teste, com pelo menos dez locutores em cada idioma na partição de teste. O corpus do EXP-084 precisa ser ampliado para essa divisão. A política segue sem implementação.

**Estado.** Família e gate adicionados. A triagem de desempenho, a interoperabilidade e a avaliação perceptual seguem pendentes.
