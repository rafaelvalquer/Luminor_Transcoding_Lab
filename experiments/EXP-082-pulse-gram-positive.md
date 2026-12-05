# EXP-082 · Certificado de energia positiva para Pulse Pairs Fused

O EXP-073 podou 22–25% das linhas, mas a mediana de encode no Xeon aumentou de 18,823 para 19,251 µs. O EXP-082 testa uma intervenção mais barata. A família `pulse-pairs-gram-positive` reaproveita a soma de quadrados da resposta ao impulso no cálculo da diagonal de Phi. Se um certificado vale para todo o subquadro, o kernel AVX2 usa o filtro de candidatos de Fused sem testar novamente a positividade das energias em cada linha. O comparador inteiro estrito e a ordem de candidatos e desempates são os mesmos. Se o certificado falha, o kernel executa Fused com o teste local. [EXP-073](EXP-073-exact-pulse-row-bounds.md)

## Certificado

Sejam `T = Σ h[i]²` a soma exata para as 40 amostras do impulso após realce de pitch, `H_i` a resposta truncada deslocada para a posição `i`, `s_i` o sinal do pulso e `q = 2^PhiScaling`. O certificado exige que `T` caiba em int32 positivo ou zero e que a expressão original de escala caiba em int32 quando o ramo de escala é usado. A soma dos quadrados de cada prefixo é limitada por `T`, assim como o valor absoluto de cada prefixo de um produto escalar por Cauchy–Schwarz. Nessas condições os acumuladores de Phi representam seus valores matemáticos.

Cada diagonal armazenada é `floor(‖H_i‖²/(2q))`. Cada termo cruzado é `s_i*s_j*floor(〈H_i,H_j〉/q)`. Com até quatro posições distintas, a energia armazenada difere de `‖Σ s_i H_i‖²/(2q)` por menos de 10 unidades. A amostra na primeira posição ocupada é apenas `±h[0]`, então a energia é positiva se `floor(h[0]²/(2q)) > 10`. A soma dos módulos das quatro diagonais e seis cruzadas é limitada por `ceil(8T/q) + 10`, que também limita os resultados intermediários de qualquer agrupamento. O caminho especializado exige esse limite dentro de int32.

A primeira etapa escolhe pulsos de pistas disjuntas. O certificado também exige duas posições válidas em cada uma das três pistas consultadas pelo top-two para excluir sentinelas. As energias positivas fazem com que o primeiro candidato vença a inicialização `(quadrado, energia) = (-1, 1)`, e todas as atualizações preservam o denominador positivo. Tanto o filtro de linhas de Fused quanto a variante usam os mesmos quadrados, inclusive em casos de wrap de correlação, e a mesma comparação inteira de 64 bits. A implementação conserva os 32 bits baixos do acumulador de Phi no caminho de fallback e mantém a expressão de escala e as demais operações do controle. O certificado não atribui comportamento novo a entradas fora das hipóteses que já expõem overflow assinado no controle.

## Verificação e medição

O teste `pulse-pairs-test` inclui limites do certificado, sentinelas, desempates, energias não positivas e wrap nas correlações e energias. A build de observação usa `-DLAB_RESEARCH_PULSE_GRAM_COUNT=ON`. O adaptador Annex A imprime `pulse_subframes_offered` e `pulse_subframes_certified` durante encode em máquinas com AVX2. As builds de tempo usam a opção desligada.

Compare O3, LTO portátil e Native+LTO contra Pulse Pairs Fused com as mesmas flags. Registre a incidência do certificado por corpus, o custo de encode e o efeito bidirecional. Use trace, PCM e bitstream de cada braço contra bcg729 e compare Annex A nos mesmos vetores. Uma série pareada contra B1 só faz sentido se o contraste isolado com Fused passar. Poda por limite de linha fica fora desta ablação.

## Validação e custo no Ryzen

A build MinGW GCC 16.2 Native+LTO de `aec5946` passou nos 163.840 casos de correlação e nas 8.192 buscas de duas pistas por variante do oráculo AVX2. Fused e Gram Positive reproduziram PCM e bitstream de bcg729 nos 21.504 quadros do trace. Os 17.536 quadros de Annex A também conferiram contra bcg729. A instrumentação certificou todos os subquadros oferecidos nos vetores oficiais de encode e em voz real.

| Entrada | Subquadros oferecidos | Subquadros certificados |
|---|---:|---:|
| Annex A | 16.552 | 16.552 |
| LibriSpeech EN | 14.418 | 14.418 |
| MLS PT | 36.990 | 36.990 |

Na triagem sem contadores, cinco pares de 5 s após 2 s de aquecimento usaram 200 chamadas PCMA e um worker fixo. Gram Positive acrescentou 1,22% de CPU na mediana pareada do encode e 1,37% no bidirecional frente a Fused. O próximo contraste deve medir se a reutilização do certificado para podar linhas compensa o custo total. Fused segue como candidato de encoder no Xeon. [Evidências](evidence/exp-082-gram-positive.zip)
