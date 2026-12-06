# EXP-096 · Busca aproximada Fixed-G1-RCM N=5

A família `fixed-g1-rcm-n5` conserva os cinco melhores singletons nas três pistas livres. O pivô global, a ordenação por razão inteira, os desempates, a aritmética modular e o fallback para bcg729 seguem o EXP-084. A largura chega a 125 combinações completas por subquadro sem fallback, frente a 64 no N=4. A expansão representa 61 combinações, ou 95,31% a mais no laço interno. Todas as larguras calculam a mesma matriz Φ e examinam os mesmos 40 singletons. O nome `fixed-g1-rcm` continua selecionando N=4. [Grade anterior](EXP-084-fixed-g1-rcm-width.md)

O N=5 pode acessar um candidato melhor segundo o objetivo de busca. Uma folha adicional também pode produzir energia nula ou negativa e acionar o fallback, mesmo quando N=4 termina normalmente. A hipótese requer medir a frequência de fallback, CPU de encode e bidirecional, interoperabilidade e qualidade de fala. A comparação de qualidade usa a referência bcg729 B1 e os critérios do EXP-084 para inglês e português, com fala limpa e ruído de 20 dB. A não inferioridade exige limite inferior unilateral de 95% maior ou igual a −0,10 MOS-LQO em cada condição. Registre também os clipes com delta inferior a −0,30. Qualquer promoção exige escuta controlada.

## Gate da implementação

O oráculo usa varreduras completas por pista para ordenar os singletons e recompõe os dez termos de Φ de cada folha com intermediários de 64 bits. O teste cobre N=2, N=3, N=4 e N=5 em 4.096 subquadros por largura. Os casos dirigidos incluem um quinto singleton que vence o candidato selecionado por N=4 e uma quinta posição com energia degenerada que causa fallback apenas em N=5. Cada família está no gate do GCC e Clang no Linux e MinGW no Windows. O gate caracteriza diferenças de encode e confere os tipos e as quantidades de quadros conforme o protocolo das aproximações.

## Política adaptativa para investigação separada

Uma opção é usar a menor margem relativa entre o quarto e o quinto singleton nas pistas livres. Para uma pista, a margem é `1 − r5/r4` quando `r4 > 0`, com `r = d²/Φii`. Se ambas as razões forem zero, a margem é zero. Um limiar próximo de zero expande somente subquadros com margem pequena. Esse sinal é heurístico, pois os termos cruzados podem alterar a vantagem na busca de quatro pulsos. Na expansão, a implementação poderia avaliar somente as 61 folhas adicionais e resolver empates segundo a ordem lexicográfica da grade completa de N=5. Uma energia inválida em qualquer folha visitada preservaria o fallback da largura escolhida.

Divida por locutor, com partições separadas em cada idioma e o mesmo agrupamento nas condições limpa e ruidosa. Congele os candidatos a limiar, a semente, a alocação e a referência antes de avaliar. Escolha na partição de desenvolvimento o limiar de menor custo entre os que atingirem a margem de qualidade e a interoperabilidade. Congele o limiar e avalie uma vez no conjunto de teste, com pelo menos dez locutores em cada idioma na partição de teste. O corpus do EXP-084 precisa ser ampliado para essa divisão. A política segue sem implementação.

## Voz e interoperabilidade

O Ryzen executou as duas famílias Native+LTO com MinGW GCC 16.2 a partir de `714cd30`. A matriz classificou N=5 como aproximação e preservou o controle upstream. Nos vetores Annex A, N=5 decodificou os mesmos 9.260 quadros que B1 com PCM idêntico. A codificação divergiu de B1 em 7.896 dos 8.276 quadros. Em oito entradas de fala licenciada, os dois braços decodificaram integralmente os 32.568 quadros do encoder ITU com PCM idêntico entre eles. O decoder ITU aceitou todo o bitstream N=5, que divergiu de B1 em 32.247 quadros.

O ViSQOL avaliou 24 clipes em cada condição, com 28.914 quadros por condição, usando o mesmo decoder B1 em ambos os braços. A condição ruidosa ficou entre 19,99989 e 20,00012 dB de SNR, com zero amostras clipadas. A tabela compara N=5 com B1. A margem exige limite inferior unilateral de 95% de pelo menos −0,10 MOS-LQO em cada célula.

| Idioma | Condição | Locutores | Média pareada | Limite inferior de 95% | Gate |
|---|---|---:|---:|---:|---|
| EN | Limpa | 12 | −0,0993 | −0,1434 | Reprovou |
| EN | Ruído a 20 dB | 12 | +0,0481 | +0,0078 | Passou |
| PT | Limpa | 10 | −0,1262 | −0,1741 | Reprovou |
| PT | Ruído a 20 dB | 10 | +0,0225 | −0,0064 | Passou |

Nenhum clipe teve delta menor que −0,30. **Decisão.** N=5 permanece experimental e reprova para promoção no protocolo atual pela margem ViSQOL em fala limpa nos dois idiomas. A interoperabilidade passou no conjunto ensaiado. A conclusão de promoção se apoia no protocolo perceptual. CPU, frequência de fallback e escuta controlada ainda não foram medidas para N=5. [Métricas e hashes](evidence/exp-096-perceptual-gate.zip)
