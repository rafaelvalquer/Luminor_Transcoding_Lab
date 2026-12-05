# EXP-091 · Síntese de curto prazo do pós-filtro em lote

O perfil em voz real atribuiu cerca de 206–209 ns por subquadro à síntese de curto prazo, 138–141 ns ao tilt e 123–132 ns ao AGC no Ryzen. O EXP-091 testa se oito chamadas independentes podem compartilhar o kernel AVX2 do EXP-075 e economizar CPU depois de contabilizar a transposição e a cópia de volta para os estados individuais. [EXP-085](EXP-085-postfilter-stage-profile.md) · [EXP-075](EXP-075-decoder-synthesis-pairs.md)

O `postFilter` gerado a partir do bcg729 preserva o caminho escalar e expõe duas etapas para o lote. A preparação executa o filtro harmônico e a compensação de tilt, incluindo a atualização da amostra de memória de longo prazo. A etapa final copia as dez amostras de histórico da síntese, aplica o AGC e desloca os buffers de resíduo no segundo subquadro. O decoder em lote usa a síntese em pares entre essas duas etapas. Todos os estados persistentes continuam no contexto canônico de cada chamada. SID, ausência de pacote, perda e lote incompleto usam `postFilter` por chamada.

A recorrência escalar e o kernel fazem o mesmo MSU em Q12. A prova considera cada coeficiente com sinal e cada amostra anterior já saturada em 16 bits. Para `Σ|coef| ≤ 61.439`, `(4.096 + Σ|coef|) × 32.768 + 2.048` é representável em `int32_t`. Cada prefixo da acumulação escalar cabe no intervalo e a soma em pares módulo 2³² produz o mesmo total antes do deslocamento aritmético e da saturação. Se algum canal ultrapassar o limite conservador, todo o grupo faz a síntese escalar para aquele subquadro. O caso excepcional de `VPMADDWD` requer dois coeficientes iguais a `INT16_MIN`, valor fora da faixa após aplicar qualquer `GAMMA_D` do bcg729.

## Validação O3 no Ryzen Windows

Com GCC 16.2.0, o trace comparou PCM, bitstream e estados com o bcg729 upstream e com a composição do EXP-081. Os três braços passaram nos mesmos 21.504 quadros, incluindo 1.470 quadros sem dados, 256 SID e 19.778 payloads ativos na entrada. O padrão de perda do trace executou o caminho de erasure. Cada trilha de estado teve 41.438.208 bytes. Os 1.625 lotes AVX2 de oito chamadas executaram 3.250 lotes de síntese de curto prazo, dois por lote de quadros. O log registra as invocações no ponto de execução do kernel.

- SHA-256 do trace de PCM e bitstream `3eea34eacf886294f9211503180c95bf5c571fe55bdc1310ea1c4f45292ceff1`.
- SHA-256 da trilha de estado `6551e833d33432bd3f2c716c75f1b1faa006f65599d5139c507c4acca20a227e`.
- Manifesto e logs locais em `build/v061-short-term/` no worktree do experimento. A execução O3 ocorreu no código do protótipo antes do commit.

```sh
python tools/prepare.py
python tools/compiler_matrix.py --family baseline --family postfilter-residual-avx2-pairs --family postfilter-residual-avx2-short-term --variant o3 --variant lto --variant native-lto --jobs 1
```

## Contrastes pareados

| Controle | Candidato | Pergunta |
|---|---|---|
| `postfilter-residual-avx2-pairs` | `postfilter-residual-avx2-short-term` | Quanto a partição e a síntese de curto prazo custam ou economizam com flags iguais? |
| Melhor bcg729 validado no host | `postfilter-residual-avx2-short-term` | A composição completa ainda supera B1 na mesma carga? |

Execute o primeiro contraste em decode e depois em bidirecional. Use voz congelada, o mesmo número de chamadas, batch 8 e afinidade de um worker dentro de cada par. Registre CPU por quadro, vazão e ocupação de lotes. Use Native+LTO no Ryzen e LTO portátil no Xeon para manter o contraste inicial com EXP-081. O segundo contraste deve usar o B1 da arquitetura, registrando as flags de cada braço.

```sh
cmake --build BUILD --target lab-baseline
BUILD/bin/lab-baseline --audio wav --wav VOZ.wav --wav-spread 1 --law pcma --export-decode-input VOZ.g729
python tools/measure_research.py compiler --build-dir BUILD --environment RYZEN --wav VOZ.wav --wav-spread --decode-input VOZ.g729 --direction decode --matrix-workers 1 --repeat 10 --seconds 5 --warmup 2 --case postfilter-residual-avx2-pairs-native-lto --case postfilter-residual-avx2-short-term-native-lto
```

O arquivo `VOZ.g729` é o corpus de decode congelado pelo encoder bcg729 com `lab-baseline --export-decode-input`. Para o contraste com B1 em Native+LTO, use `--case baseline-native-lto` no lugar do primeiro `--case`. Para LTO portátil, use os sufixos `-lto` nos candidatos e `--case baseline-lto-control` quando esse alvo corresponder a B1. As medições cronometradas, os gates LTO e a equivalência com voz real do novo estágio estão pendentes.
