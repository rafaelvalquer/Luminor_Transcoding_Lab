# EXP-094 · Síntese de curto prazo do pós-filtro em lotes parciais

O EXP-090 vetorizou a síntese LPC inicial em grupos de quatro a sete chamadas. O EXP-091 acelerou a síntese de curto prazo do pós-filtro em grupos de oito. O EXP-094 combina os dois e mantém os braços anteriores como controles. [EXP-090](EXP-090-partial-decoder-synthesis.md) · [EXP-091](EXP-091-batched-postfilter-synthesis.md)

As duas sínteses em pares AVX2 aceitam grupos de quatro a oito chamadas ativas. Para cada subquadro, a preparação do pós-filtro lê apenas as primeiras `count` chamadas. O scratch SoA é inicializado com zeros no lote parcial. Cada lane ausente parte de entrada, coeficientes e histórico iguais a zero, e a recorrência `sat16((4096·entrada − Σ coef·histórico + 2048) >> 12)` mantém a saída zero. Os produtos e as somas permanecem na lane correspondente à chamada. O scatter, o AGC e a atualização dos históricos percorrem apenas as chamadas ativas e o histórico canônico permanece em cada contexto. O limite `Σ|coef| ≤ 61.439` do EXP-091 continua aplicado a cada lane ativa. Se uma falhar, o grupo usa a síntese escalar naquele subquadro. Em grupos abaixo de quatro chamadas, o pós-filtro usa o wrapper por chamada. SID, ausência de pacote e erasure continuam no decoder upstream.

## Contrastes pareados

| Controle | Candidato | Efeito isolado |
|---|---|---|
| `postfilter-residual-avx2-short-term` | `postfilter-residual-avx2-short-term-partial` | Habilitar as duas sínteses em lote parcial sobre o EXP-091 |
| `postfilter-residual-avx2-partial` | `postfilter-residual-avx2-short-term-partial` | Adicionar a síntese de curto prazo em lote ao EXP-090 |
| `ENCODER-decoder-partial-residual` | `ENCODER-decoder-short-term-partial-residual` | Adicionar a síntese de curto prazo com o mesmo encoder |
| `postfilter-residual-avx2-short-term-partial` | `ENCODER-decoder-short-term-partial-residual` | Adicionar o encoder mantendo o decoder do EXP-094 |

`ENCODER` pode ser `pulse-pairs-fused` ou `pulse-pairs-indexed-target`. A matriz inclui os contrastes para O3, LTO e Native+LTO. Em cada host, use as mesmas flags, corpus congelado, afinidade e carga dentro de cada par. O contraste contra o EXP-091 precisa exercitar lotes parciais. Na grade com pacing e `ptime` de 20 ms, 80, 100, 120 e 140 chamadas em tráfego distribuído exercitam respectivamente grupos de 4, 5, 6 e 7. Inclua também uma carga alinhada com lotes de oito. Registre CPU por quadro, vazão, distribuição dos lotes, atrasos e perdas. Compare os braços com encoder no bidirecional após o gate de bitstream.

```sh
python tools/prepare.py
python tools/compiler_matrix.py --family baseline --family postfilter-residual-avx2-partial --family postfilter-residual-avx2-short-term --family postfilter-residual-avx2-short-term-partial --variant o3 --jobs 1
cmake --build BUILD --target lab-baseline
python tools/measure_research.py decoder-occupancy --build-dir BUILD --environment HOST --decode-input VOZ.g729 --occupancy-variant o3 --occupancy-short-term-partial --occupancy-calls 100 --case partial-20ms-mc8 --case short-term-20ms-mc8 --case short-term-partial-20ms-mc8
```

O gate compara PCM, bitstream e estado quadro a quadro. Em host AVX2, exige contagens de síntese de curto prazo realmente executada em lotes completos e parciais. O contador de ocupação do benchmark identifica o despacho da primeira síntese e a distribuição de largura. O trace mede separadamente o despacho do pós-filtro, que depende também do limite dos coeficientes.

O snapshot `708107c` passou nos gates O3 de Linux GCC, Linux Clang e Windows MinGW. A campanha de desempenho e a equivalência em voz real seguem pendentes. [CI](https://github.com/rafaelvalquer/Luminor_Transcoding_Lab/actions/runs/47520342965)
