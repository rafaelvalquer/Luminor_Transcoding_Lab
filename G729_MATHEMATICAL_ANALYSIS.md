# Análise matemática do G.729

O encoder bcg729 processa quadros de 80 amostras em dois subquadros de 40. O pré-processamento e a filtragem usam estado por canal. O LPC deriva coeficientes de ordem 10 a partir da janela e de autocorrelações, e a recursão Levinson–Durbin introduz dependência entre ordens. A transformação LP–LSP e a quantização das frequências produzem a representação espectral. O pitch de malha aberta restringe a busca no codebook adaptativo. A busca fina e a interpolação atualizam a excitação. O codebook fixo estima os pulsos residuais. Os ganhos quantizados e os filtros de síntese mantêm o estado necessário aos próximos quadros. [G.729 Annex A](https://www.itu.int/rec/T-REC-G.729/)

## Pitch de malha aberta

O controle upstream avalia 20 atrasos em `[20,39]`, 40 em `[40,79]` e 32 atrasos pares em `[80,142]`. Há mais um ou dois produtos escalares na busca ao redor do vencedor do terceiro intervalo e três para normalização. Cada correlação soma 40 produtos de amostras em posições pares. O perfil histórico do baseline mediu aproximadamente 97 correlações por chamada de pitch, em linha com esse limite. O vetor de entrada é reescalado quando uma soma de energia em 64 bits ultrapassa o limite de 32 bits. A igualdade em um candidato mantém o primeiro atraso visitado. Uma implementação que calcule várias correlações em paralelo precisa aplicar as mesmas comparações na ordem original. A energia dos outros atrasos não é necessária no caminho atual.

## Codebook fixo

O produto entre alvo e impulso para cada deslocamento de 0 a 39 possui `40 - deslocamento` termos. A soma desses comprimentos dá 820 multiplicações por subquadro nessa etapa de correlação. A construção de Phi usa somas parciais e realiza 32 chamadas para diagonais, mais o processamento de escalas e sinais. Na seleção de pulsos, quatro combinações de ordem/faixa fazem a busca em pares. Cada combinação examina dois candidatos iniciais em uma faixa, oito possibilidades para o segundo pulso e 64 pares para os últimos dois pulsos.

Na busca interna, a contribuição `ADD32(Phi[j][j], ADD32(Phi[j][m2], Phi[j][m3]))` depende de `j` e dos pulsos já fixados. Ela pode ser calculada uma vez para cada um dos oito índices `j` e reaproveitada nas oito escolhas de `i`. A ablação conserva a árvore de soma, os tipos e as comparações estritas do controle. Assim, para cada combinação, retira até `(64 - 8) × 2 = 112` somas da avaliação dos pares, em troca de armazenamento local e de leituras. As medições de codec completo determinam o saldo dessa troca. [EXP-039](experiments/EXP-039.md)

## Critério para vetorização

O experimento de fusão calcula fora da diagonal principal apenas lags que não são múltiplos de cinco, como o upstream. Cada diagonal produz os mesmos prefixos `Σ h[k]h[k + lag]`. Determinada a escala pela diagonal principal, o valor ajustado por sinal pode ser gravado diretamente nas posições simétricas. A busca continua lendo a matriz densa e preserva seus critérios de desempate. [EXP-050](experiments/EXP-050.md)

Uma reorganização precisa preservar saturações, deslocamentos, formatos Q, ordenação de desempates e efeitos sobre o estado. Para uma região que representa fração `P` do custo original, com ganho `S` e custo adicional normalizado `O`, o ganho global previsto é `1 / ((1 - P) + P/S + O)`. No batching, `O` inclui cópias, transposição e publicação do resultado. Os tempos inclusivos do profiler ajudam a localizar regiões amplas. Os tempos exclusivos instrumentados incluem overhead dos relógios e devem ser confrontados com amostragem e medições sem instrumentação. [Revisão científica](SCIENTIFIC_LITERATURE_REVIEW.md)
