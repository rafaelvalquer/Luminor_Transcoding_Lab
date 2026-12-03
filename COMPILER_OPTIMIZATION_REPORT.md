# Pesquisa de compilação G.729

## Matriz disponível

Os alvos opcionais são habilitados com `-DLAB_BUILD_RESEARCH_MATRIX=ON`. Cada família da matriz pode ser construída em O2, O3, O3 sem autovetorização, Native, LTO, Native + LTO, Native + PGO e Native + PGO + LTO. O IPO precisa passar na verificação do CMake. O PGO exige GCC e os perfis gerados para o mesmo alvo, diretório de compilação e compilador.

| Família | Backends isolados na execução |
| --- | --- |
| `baseline` | bcg729 original, B0 |
| `candidate` | Scalar, Pitch, Combined, LPC Fast, Combined Multi e Auto |
| `scalar-static` | Scalar |
| `pitch-static` | Pitch |
| `combined-static` | Combined |
| `phi-hoist` | Scalar com reutilização de energia no fixed codebook, somente O3 |

As flags de pesquisa são aplicadas ao codec. O runner e o runtime usam as flags normais da build Release. As primitivas continuam em um alvo compilado com AVX2. Os controles históricos O2, Native, No Vector e Native + LTO continuam disponíveis pelos alvos da v0.2. O alvo histórico `lab-lto` também aplica IPO ao runner, uma diferença de configuração em relação aos novos controles de LTO do codec.

```powershell
python tools/prepare.py
python tools/compiler_matrix.py --family baseline --family candidate --variant o3 --variant native-lto --backend avx2-combined
python tools/compiler_matrix.py --family candidate --family combined-static --variant o3 --backend avx2-combined
python tools/compiler_matrix.py --family baseline --family candidate --variant pgo --variant pgo-lto --backend avx2-combined
```

O script usa uma pasta inédita em `build/compiler-matrix/` por padrão e mantém comandos, logs, hashes do corpus, perfis e traces de referência. Use `--training-wav` com voz autorizada em PCM16 mono a 8 kHz para incluí-la no treinamento. O conjunto padrão usa sinais sintéticos, silêncio e um WAV determinístico com três níveis de ruído. A validação usa uma sequência independente. Faça a validação no host que compilou as variantes Native.

Para uma cópia do projeto exportada pelo laboratório, passe `--source-metadata caminho/source.json` para vincular a execução ao hash do snapshot. Use `--vector-width 128`, `256` ou `512` para variar a preferência do compilador e `--tune cascadelake` para ajustar o escalonamento em uma comparação Native para Intel. A ISA das builds Native continua sendo selecionada por `-march=native` no host. O paralelismo padrão do GCC no link de LTO é de um job e pode ser ajustado com `--lto-jobs`.

## Evidência do código gerado

No Windows, `gcc -Q -O3 -march=native --help=target` identificou `znver3` para `-march` e `-mtune`. O `objdump` 2.47.20260726 inspecionou os binários da v0.2 já existentes em `build/bin`. Os números contam instruções do trecho estático que citam um registrador vetorial. A contagem depende do unrolling, das versões alternativas de um loop e dos limites dos símbolos. A frequência de execução de cada instrução exige medição dinâmica.

| Função | O2, XMM | O3 portátil, XMM | O3 No Vector, XMM | O3 Native, YMM |
| --- | ---: | ---: | ---: | ---: |
| `computeLP` | 166 | 333 | 0 | 781 |
| `findOpenLoopPitchDelay` | 43 | 587 | 0 | 464 |
| `adaptativeCodebookSearch` | 290 | 1.161 | 30 | 160 |
| `fixedCodebookSearch` | 78 | 392 | 6 | 130 |

O3 portátil já emite `pmaddwd` nas rotinas de LPC, pitch e fixed codebook. Os acessos XMM restantes em `adaptativeCodebookSearch` no controle sem vetorização são instruções de movimentação. Native emite, entre outras, `vpmulld` na busca adaptativa e `vperm2i128` no LPC. O Native + LTO preserva o uso de YMM em pitch e fixed codebook e muda a organização das chamadas. `nm` aponta `bcg729Encoder.constprop.0` e `computeLPCoefficientAutocorrelation.lto_priv.0`, enquanto `computeLP` e `adaptativeCodebookSearch` deixam de ter um corpo independente sob os nomes originais. Essas evidências sustentam hipóteses distintas sobre autovetorização, especialização e chamadas. O efeito de cada hipótese sobre CPU por frame depende de comparação pareada.

```powershell
gcc -Q -O3 -march=native --help=target
objdump -d --no-show-raw-insn --disassemble=computeLP build/bin/lab-native.exe
nm build/bin/lab-lto.exe | Select-String 'computeLP|adaptativeCodebookSearch|bcg729Encoder'
```

## Validação disponível

O trace contém 21.504 registros de frames em dois seeds e em lotes de 1, 4, 8, 13 e 16 canais, alternando VAD desligado e ligado. Compara os bytes emitidos e cada amostra PCM16 do decodificador, incluindo perda controlada. A referência B0 produziu 19.778 frames de voz, 256 SID e 1.470 sem transmissão. O arquivo completo tem 3.660.436 bytes e SHA-256 `3eea34eacf886294f9211503180c95bf5c571fe55bdc1310ea1c4f45292ceff1`.

No Windows com GCC 16.2.0, o baseline Native + LTO e as variantes O3 e Native + LTO do candidato igualaram integralmente a referência. Os seis backends da matriz dinâmica passaram em ambas as builds. Scalar, Pitch e Combined Static O3 também passaram. A evidência cobre as entradas do trace e a equivalência com bcg729. A avaliação com voz licenciada, vetores oficiais e a medição em Cascade Lake ainda estão pendentes.

Os quatro alvos PGO testados no mesmo host, `baseline-pgo`, `baseline-pgo-lto`, `candidate-pgo` e `candidate-pgo-lto`, geraram 25 arquivos `.gcda` por alvo. O candidato foi treinado e validado no modo `avx2-combined`. Cada alvo usou três cargas de um segundo para testar o ciclo de instrumentação, treinamento, recompilação e validação. A compilação com `-fprofile-use`, `-Werror=missing-profile` e `-Werror=coverage-mismatch` concluiu sem avisos de perfil ausente ou incompatível. Os quatro executáveis passaram na comparação integral do trace. O manifesto e os logs estão em `build/research-pgo-check/`. A seleção de B1 por throughput ou CPU por frame exige repetições com um corpus de avaliação independente.
