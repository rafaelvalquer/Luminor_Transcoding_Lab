# EXP-102 · Interpolação fracionária do codebook adaptativo

O braço experimental `adaptive-interp-avx2` habilita o mesmo kernel em `generateAdaptativeCodebookVector` no encoder e `computeAdaptativeCodebookVector` no decoder. O trecho escalar original fica disponível para a configuração padrão, máquinas sem AVX2 e argumentos fora do domínio do kernel. A escolha da fase, a ordem de desempate do encoder e a manutenção dos estados do codec continuam nos pontos upstream.

Para fração `+1`, o código usa atraso efetivo `d = pitch + 1` e fase 2. Para `−1` ou `0`, usa `d = pitch` e fase 1 ou 0. O primeiro código de pitch do decoder pode produzir `19/+1`, efetivo 20. O código relativo extremo da segunda subtrama pode produzir `144/−1`, efetivo 144. O kernel aceita as três frações e `20 ≤ d ≤ 144`. Para um bloco de oito saídas iniciado em `n`, a última leitura é `n + 17 − d < n`, e a primeira leitura do primeiro bloco é `−d − 9 ≥ −153`. As cinco escritas de oito amostras preservam o histórico de 154 palavras. O bloco seguinte pode ler a saída recém-gravada, como no escalar.

Cada lane soma os 20 produtos Q15 de uma posição. A soma dos módulos dos taps de `b30` é 53.535 para fase 0 e 59.398 para fases 1 e 2. O limite `59.398 × 32.768 + 16.384 = 1.946.370.048` cabe em `int32_t` para qualquer padrão PCM16 e também limita cada prefixo. Portanto, o agrupamento das multiplicações não altera arredondamento, deslocamento aritmético ou saturação.

O oráculo independente usa uma soma em 64 bits, percorre os taps pela ordem temporal e arredonda por divisão explícita. O teste compara por byte as duas funções upstream com dispatch, o kernel direto e o oráculo para os atrasos brutos 19 a 144 e frações −1, 0 e +1. Inclui zeros, extremos, alternância, ruído e sinais alinhados aos taps para saturação positiva e negativa. Cada caso avança quatro subquadros e confere todo o histórico e as sentinelas. O teste também verifica fallbacks e recusa de argumentos inválidos. O trace de codec compara bitstream, PCM e estado do decoder em chamadas independentes.

```sh
python tools/prepare.py
python tools/compiler_matrix.py --family baseline --family fixed-wrap --family adaptive-interp-avx2 --variant o3 --variant lto --variant native-lto --jobs 1
```

O oráculo e o trace diferencial passaram em Linux GCC, Linux Clang e Windows MinGW. A revisão independente confirmou os limites de memória, a recorrência e a aritmética do kernel. [CI do protótipo](https://github.com/rafaelvalquer/Luminor_Transcoding_Lab/actions/runs/47592794415)

Compare `adaptive-interp-avx2` com `fixed-wrap` sob as mesmas flags em encode, decode e bidirecional, com corpus e afinidade comuns. Os pares estão na matriz de benchmarks. Confirme equivalência nos corpora de voz e avalie a economia contra o melhor baseline de cada arquitetura.
