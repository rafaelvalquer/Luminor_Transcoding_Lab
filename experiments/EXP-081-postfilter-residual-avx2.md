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

O gate de trace passou e o oráculo do resíduo conferiu 10.000 subquadros. Essa primeira série comparou A (bcg729) com C (resíduo) e teve resultado bidirecional inconclusivo. [Evidência bruta, ambiente e manifestos](evidence/exp-081-postfilter-residual.zip)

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

### Gate em entradas reais

Em 25.704 quadros LibriSpeech EN e MLS PT, um oráculo escalar confrontou 51.408 chamadas AVX2 do resíduo e 51.408 chamadas forçadas pelo fallback do mesmo decoder. A comparação conferiu os dois buffers e o PCM, com voz ativa, SID, quadros sem dados e apagamentos exercitados. A execução MinGW GCC 16.2 O3 só habilita os hooks de diagnóstico no build do oráculo.

As quatro engines Native+LTO conferiram os 17.536 quadros de Annex A (8.276 de encode e 9.260 de decode) contra bcg729. O controle upstream apresentou diferenças frente à ITU em 8.272 quadros de encode e 9.257 quadros de decode. A comparação com a ITU é independente do gate de equivalência e não mede a qualidade perceptual.

### Triagem com A, B, C e D

Cada linha usa cinco pares de 5 s após 2 s de aquecimento, com voz LibriSpeech EN congelada, 200 chamadas PCMA, 20 ms por pacote e um worker em CPU 0. A economia pareada usa a mediana dos percentuais por repetição. A série de cinco pares é uma triagem sem intervalo bootstrap.

| Host e flags | Direção | A µs/quadro | B µs/quadro | C µs/quadro | D µs/quadro | Economia C/B | Economia D/C | Economia D/A |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Xeon Linux, GCC LTO portátil | Decode | 4,451 | 4,449 | 4,172 | 3,818 | 6,30% | 8,55% | 14,32% |
| Xeon Linux, GCC LTO portátil | Bidirecional | 12,249 | 12,217 | 12,045 | 11,864 | 1,24% | 1,69% | 3,32% |
| Ryzen Windows, GCC O3 | Decode | 2,511 | 2,450 | 2,307 | 2,103 | 6,27% | 9,12% | 16,11% |
| Ryzen Windows, GCC O3 | Bidirecional | 7,020 | 6,993 | 6,847 | 6,817 | 1,92% | 0,31% | 2,94% |
| Ryzen Windows, GCC Native+LTO | Decode | 2,312 | 2,296 | 2,266 | 2,044 | 1,28% | 9,59% | 11,79% |
| Ryzen Windows, GCC Native+LTO | Bidirecional | 6,425 | 6,531 | 6,446 | 6,474 | 1,29% | 0,75% | −1,02% |
| Ryzen Debian em Docker, GCC LTO | Decode | 2,583 | 2,605 | 2,440 | 2,239 | 6,34% | 9,00% | 12,59% |
| Ryzen Debian em Docker, GCC LTO | Bidirecional | 7,373 | 7,382 | 7,129 | 7,177 | 2,54% | −0,67% | 2,45% |
| Ryzen Debian em Docker, Clang O3 | Decode | 2,512 | 2,473 | 2,380 | 2,090 | 4,20% | 11,53% | 16,80% |
| Ryzen Debian em Docker, Clang O3 | Bidirecional | 7,238 | 7,204 | 7,305 | 7,096 | −0,37% | 2,31% | 1,96% |
| Ryzen Debian em Docker, Clang LTO | Decode | 2,575 | 2,597 | 2,472 | 2,215 | 4,77% | 11,43% | 14,25% |
| Ryzen Debian em Docker, Clang LTO | Bidirecional | 7,098 | 6,961 | 6,987 | 6,920 | 0,12% | 2,30% | 2,70% |

O Clang O3 em Docker com UBSan fatal conferiu B, C e D em 21.504 quadros e 41.438.208 bytes de estado por variante, com as opções de sanitização presentes nas linhas de compilação. Os ensaios de desempenho do Docker rodaram em builds sem sanitização. Os manifestos registram os hashes de fontes e binários de cada série. [Evidências Docker](evidence/exp-081-ryzen-linux.zip)

O microkernel isolado usou 14.418 subquadros do decode LibriSpeech, com SHA-256 do fixture `1a7c31251d1bc1eefed46c4f30811e2fd171ec73fcfd1b21d8a6176a5c3e8726`. Em dez pares alternados na CPU 0 do Ryzen, o custo mediano do resíduo caiu de 48,68 para 21,17 ns por subquadro. A economia pareada foi de 56,52% [55,56%, 58,70%] e os checksums coincidiram em todas as repetições. Essa métrica inclui o custo da chamada ao kernel e a leitura do fixture.

Com `LAB_RESEARCH_DECODER_PROFILE=ON`, o escopo de instrumentação abrange `postFilter()` completo em B e C. Em três pares de 5 s no Ryzen Windows Native+LTO, as medianas instrumentadas por subquadro foram 499,26 ns em B e 484,69 ns em C. A economia pareada mediana foi de 2,71%. A medida inclui o escopo de perfil e ilustra a diluição do ganho do kernel. As tabelas de CPU do decoder e do pipeline usam os binários sem instrumentação.

### Confirmação bidirecional no Xeon

Dez pares alternados compararam A e D, com 120 s por braço, 15 s de aquecimento, 200 contextos PCMA, ptime de 20 ms, afinidade fixa na CPU lógica 0 e o mesmo WAV congelado. Os dois braços usaram GCC LTO portátil da toolchain privada. O snapshot limpo parte de `d1b2a1c` e usa o SHA-256 de fontes `8c224566478db32f4bfd561843dd06f78489a8e3bb8b4590eaf56180842eb990`. O manifesto registra a identidade de cada executável.

| Braço | CPU mediana por quadro | Vazão mediana |
|---|---:|---:|
| A, bcg729 | 12,336 µs | 81.050 quadros/s |
| D, resíduo e pares AVX2 | 11,968 µs | 83.544 quadros/s |

D economizou 2,85% de CPU na mediana pareada [2,59%, 3,30%] e obteve razão mediana de vazão 1,0293×. No trace da campanha, toda a saída PCM, bitstream e os 41.438.208 bytes de estado coincidiram com A. D exercitou 1.625 grupos AVX2. A vazão é de um worker sem pacing. A capacidade sustentável precisa do gate de prazos com chegadas distribuídas. [Manifestos e resultados brutos da ablação](evidence/exp-081-ablation.zip)
