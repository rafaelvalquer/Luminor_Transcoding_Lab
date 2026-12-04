# EXP-081 · Vetorização do resíduo do pós-filtro

No perfil instrumentado do EXP-079, pós-filtro e pós-processamento juntos representaram cerca de 1,3 µs por quadro, a maior etapa do decoder em lote. O resíduo da equação 79 de Annex A tem dez taps, e cada amostra usa apenas a fala já reconstruída. A hipótese é vetorizar oito amostras na mesma chamada e reduzir o custo no decoder, inclusive quando há uma única chamada no lote. [G.729 (06/2012)](https://www.itu.int/rec/T-REC-G.729-201206-I/en)

Para cada amostra `n`, a soma `4096·fala[n] + Σ coef[k]·fala[n−1−k]` usa aritmética módulo 2³². A variante agrupa os dez produtos em cinco pares com `VPMADDWD`, preservando a soma modular inclusive para dois produtos `INT16_MIN²`. O resíduo satura após arredondar em Q12. A saída escalada divide o resíduo já saturado por quatro com arredondamento em 32 bits. Essa extensão preserva o caso em que `INT16_MAX + 2` excede 16 bits. [Referência de instruções Intel](https://www.intel.com/content/dam/www/public/us/en/documents/manuals/64-ia-32-architectures-software-developer-vol-2b-manual.pdf#page=304)

O protótipo muda só o resíduo. O código de seleção do atraso, as comparações estritas e os buffers de estado seguintes mantêm sua ordem. O pipeline experimental requer gate diferencial com o mesmo corpus e flags do controle. A geometria do kernel inclui as dez amostras históricas antes de `fala[0]`, sem reconstrução de lote por chamada.

## Triagem pareada no Xeon

No Xeon 8259CL foram executados dez pares por direção, com LTO portátil, um worker na CPU 0, 200 chamadas PCMA, cinco segundos de medição e dois de aquecimento. A voz inglesa congelada tem fingerprint `28edc477244318f0`. O manifesto da campanha registra os hashes dos executáveis e o snapshot medido a partir de `7e93e8b` com alterações locais. A implementação foi integrada em `c6aee2b`.

| Direção | Controle, CPU/quadro | Resíduo, CPU/quadro | Economia pareada de CPU (IC95%) | Vazão, controle → resíduo |
|---|---:|---:|---:|---:|
| Decode | 4,458 µs | 4,167 µs | 6,57% [6,45%, 6,67%] | 224.286 → 239.933 quadros/s |
| Bidirecional | 12,230 µs | 12,083 µs | 1,05% [−1,53%, 1,34%] | 81.753 → 82.745 quadros/s |

O gate de trace passou e o oráculo do resíduo conferiu 10.000 subquadros. A série comparou A (bcg729) com C (resíduo). Faltam B (fixed-wrap sem resíduo) e D (resíduo com síntese em pares), o contraste com os melhores controles por host e a confirmação longa. O resultado bidirecional permanece inconclusivo. [Evidência bruta, ambiente e manifestos](evidence/exp-081-postfilter-residual.zip)

## Limite para os coeficientes do decoder

Cada coeficiente do resíduo é `MULT16_16_P15(LPC[k], GAMMA_N[k])`. Os dez `GAMMA_N[k]` são positivos, somam 39.947 e limitam em módulo cada coeficiente correspondente. Com fala e LPC de 16 bits, todo prefixo da acumulação escalar, inclusive o arredondamento de 2.048, tem módulo no máximo `(4096 + 39947) × 32768 + 2048 = 1.443.203.072`. Assim, a versão escalar do resíduo no decoder cabe em 32 bits com sinal.

Para coeficientes arbitrários de 16 bits, o oráculo e o kernel somam módulo 2³². Dois produtos de `INT16_MIN × INT16_MIN` no mesmo par dão `0x80000000`. Dois pares com esse valor cancelam exatamente. Após arredondar e deslocar, o kernel satura para PCM16 e calcula a saída em Q−2 em 32 bits. Os extremos escalados são −8.192 e +8.192. A leitura cobre as posições −10 a 39 da fala e os dez coeficientes. Cada saída escreve 40 amostras.

## Ablação

| Braço | Árvore | Resíduo | Síntese |
|---|---|---|---|
| A | bcg729 upstream | Escalar | Por chamada |
| B | fixed-wrap | Escalar | Por chamada |
| C | fixed-wrap | AVX2 com fallback escalar | Por chamada |
| D | fixed-wrap | AVX2 com fallback escalar | Pares AVX2 para oito chamadas ativas, com fallback |

O trace sintético continua comparando PCM e bitstream e inclui uma trilha separada de todos os campos do estado do decoder e de CNG. A trilha grava os offsets dos dois ponteiros internos relativos aos buffers e compara os bytes com A no mesmo host. A verificação de estados de D também compara o lote com o decoder direto da sua própria build.

Os contrastes principais são B/A para fixed-wrap, C/B para resíduo, D/C para composição e C/A e D/A para o efeito total. Na grade Native+LTO, o runner de B, C e D usa IPO e o runner do A histórico mantém seu build original. O código do codec usa Native+LTO nos quatro. A ablação C/B e D/C tem as mesmas flags de runner. Em O3 e LTO portátil, os quatro runners usam as mesmas flags.
