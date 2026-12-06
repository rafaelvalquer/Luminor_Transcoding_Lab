# EXP-100 · Recorrência de ganho SIMD no decoder em lote

O EXP-100 integra a recorrência AGC do EXP-097 no pós-filtro do EXP-094. Após a síntese de curto prazo, o cálculo de energia e do ganho de escala permanece escalar e reutiliza as expressões upstream. O AGC lê diretamente as amostras temporárias SoA da síntese e escreve o PCM no espaço já usado pela entrada de tilt. Isso evita uma nova transposição de entrada. [EXP-094](EXP-094-partial-postfilter-synthesis.md) · [EXP-097](EXP-097-postfilter-agc-recurrence.md)

A cópia canônica de histórico de curto prazo ainda ocorre antes do cálculo de energia. Energia filtrada zero desabilita a recorrência daquela lane, preserva o PCM do filtro de curto prazo e zera o ganho anterior. Energia reconstruída zero com denominador positivo preserva a recorrência com ganho de escala zero. O ganho final só é gravado para chamadas ativas. Os resíduos são deslocados no segundo subquadro, seguidos pelo pós-processamento de cada chamada.

O mesmo limite de coeficientes e o mesmo despacho do EXP-094 determinam o acesso à síntese vetorial em lotes de quatro a oito chamadas. Se o limite recusar um subquadro, ambas as etapas daquele grupo seguem o caminho escalar. Abaixo de quatro chamadas e para SID, quadros sem dados e perda, o pós-filtro mantém o caminho por chamada. Lanes de preenchimento permanecem no buffer temporário.

## Contraste e gate

Compare `postfilter-residual-avx2-short-term-partial-agc` com `postfilter-residual-avx2-short-term-partial`, usando flags, corpus, ocupação de lotes e afinidade iguais em cada par. A matriz associa o par nos sufixos O3, LTO e Native+LTO e inclui o candidato O3 nos três jobs de CI. O trace exige PCM, bitstream e estado idênticos ao bcg729, incluindo `previousAdaptativeGain` e os buffers de pós-filtro. Conta invocações efetivas do AGC e exige igualdade com a contagem de síntese de curto prazo, tanto no total como nos grupos parciais. Hosts AVX2 precisam exercitar também grupos completos.

```sh
python tools/prepare.py
python tools/compiler_matrix.py --family baseline --family postfilter-residual-avx2-short-term-partial --family postfilter-residual-avx2-short-term-partial-agc --variant o3 --variant lto --variant native-lto --jobs 1
```

Verificação estática do protótipo concluída. Compilação, execução do gate e contraste cronometrado pendentes.

## Triagem Xeon com LTO portátil

No snapshot `cbe4eb5`, as três builds reproduziram 21.504 quadros e 41.438.208 bytes de estado. O AGC AVX2 executou 5.546 subquadros no trace, incluindo 2.296 em lotes parciais, com cobertura igual à síntese de curto prazo. A comparação usou 200 chamadas PCMA, ptime de 20 ms, um worker fixo e dez pares alternados de 5 s após 2 s de aquecimento. Os braços usaram a mesma voz inglesa e o mesmo G.729 congelado.

O AGC economizou **3,77% em decode** [3,62%, 4,44%], de 3,408 para 3,281 µs/quadro, e **0,45% no bidirecional** [0,37%, 3,45%], de 11,620 para 11,568 µs/quadro. Os intervalos bootstrap são exploratórios. O efeito bidirecional pequeno e a variabilidade de algumas rodadas justificam avaliar a composição e uma janela prolongada. [Manifesto e métricas dos 40 ensaios](evidence/exp-100-xeon-agc.zip)
