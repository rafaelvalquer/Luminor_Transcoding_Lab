# EXP-105 · Gate diferencial de codec com fala real

O gate aceita fala local em PCM mono de 8 kHz, int16 little-endian, em quadros completos de 80 amostras. Cada chamada tem contextos independentes. As chamadas percorrem o mesmo corpus a partir de offsets uniformemente espaçados, dando uma volta no arquivo, e as saídas são gravadas por número do canal em cada instante. O modo `--vad` ativa o encoder VAD/DTX. Em ambos os modos, o trace injeta erasures pelo padrão determinístico existente. O formato canônico de PCM, payload e estado de decoder é o mesmo dos traces sintéticos. Os traces sintético e de ciclo de vida conservam as invocações existentes. [EXP-102](EXP-102-adaptive-fractional-interpolation.md)

## Gate de encode e decode

```sh
ffmpeg -i VOZ.wav -ac 1 -ar 8000 -f s16le VOZ.pcm
python tools/validate_real_codec_trace.py --reference BUILD/bin/codec-trace-baseline-o3 --candidate BUILD/bin/codec-trace-adaptive-interp-avx2-o3 --pcm16le VOZ.pcm --channels 13 --vad
```

Use o sufixo `.exe` no Windows. A entrada deve ter um múltiplo de 160 bytes. Execute em `--channels 1`, `8` e `13` para cobrir chamadas únicas, lotes cheios e caudas. Execute com e sem `--vad` para cobrir estados de DTX e fala ativa. Para um decoder batched, `--require-decoder-avx2` impede que a comparação passe sem exercitar grupos SIMD. Esse contador cobre o despacho em lote do decoder. O oráculo isolado do EXP-102 continua responsável por exercitar as faixas e verificar o despacho da interpolação fracionária.

## Gate de decode congelado

```sh
BUILD/bin/codec-trace-baseline-o3 --pcm16le VOZ.pcm 13 vad baseline CONGELADO.trace CONGELADO.states
python tools/validate_real_codec_trace.py --reference BUILD/bin/codec-trace-baseline-o3 --candidate BUILD/bin/codec-trace-postfilter-residual-avx2-short-term-partial-agc-o3 --g729-trace CONGELADO.trace --channels 13 --require-decoder-avx2
```

O replay lê o tamanho e o payload de cada registro canônico e descarta o PCM salvo. Aceita payloads de 0, 2 ou 10 bytes e refaz os erasures determinísticos. Use um trace gerado pelo modo PCM com a mesma contagem de canais. O formato não carrega cabeçalho de geometria e o leitor verifica registros completos e divisibilidade da sequência pelo número de canais. O modo não instancia encoders. Ele permite isolar o decoder com os payloads congelados do controle.

O runner compara o trace e o estado byte a byte e registra SHA-256 e contagens, incluindo o número de registros ativos, SID, sem dados e erasures. O estado canônico cobre o decoder e usa a representação nativa do host. Compare os braços no mesmo host. O teste do encoder cobre o bitstream gerado e a sequência de saídas ao longo de chamadas contínuas. Os arquivos temporários do runner são descartados. Corpus, traces congelados e saídas brutas ficam locais e fora do Git.

As verificações de parser, comparação e despacho exigido foram exercitadas com executáveis simulados. Compilação dos binários e validação com voz real pendentes.
