# EXP-107 · Estado semântico do encoder G.729 com voz real

O gate do EXP-105 compara PCM, bitstream e estado do decoder. O EXP-107 acrescenta um arquivo separado com o estado semântico do encoder após cada quadro de cada chamada, na mesma ordem por instante e canal da saída do EXP-105. As invocações anteriores e os arquivos de trace e estado do decoder conservam o formato. O replay de G.729 congelado continua sem encoder. [EXP-105](EXP-105-real-codec-trace.md)

```sh
python tools/validate_real_codec_trace.py \
  --reference BUILD/bin/codec-trace-baseline-o3 \
  --candidate BUILD/bin/codec-trace-adaptive-interp-avx2-o3 \
  --pcm16le VOZ.pcm --channels 13 --encoder-state --vad
```

Retire `--vad` para medir somente o caminho ativo. No executável nativo, `--pcm16le INPUT CHANNELS active|vad BACKEND TRACE DECODER_STATES ENCODER_STATES` acrescenta o último arquivo. Use o sufixo `.exe` no Windows. O runner confere os bytes, o número de registros e os hashes. Os intermediários ficam no diretório temporário local.

## Domínio do snapshot

A referência é o bcg729 fixado pelo laboratório. `initBcg729EncoderChannel`, `initBcg729VADChannel` e `initBcg729DTXChannel` zeram os campos alocados antes de inicializar seus valores. O encoder ativo e o caminho SID/DTX deslocam os históricos antes de retornar. O snapshot grava os campos de tamanho fixo, sem endereços, padding ou objetos de C++.

- Encoder comum. Inclui os 160 elementos persistentes do sinal, 143 de entrada ponderada, 154 de excitação e dez da memória do filtro alvo. As caudas são preenchidas no próximo quadro antes do consumo. Inclui históricos LSP/LSF, ganho e quatro valores do filtro de entrada. Os dois ponteiros de sinal viram índices de 16 bits no buffer do próprio canal, com −1 para ausência. A presença das extensões VAD e DTX usa um byte por contexto.
- VAD. Inclui médias, contadores, estado de suavização e o histórico de energia. Omite o slot que o próximo quadro escreve antes da leitura. Zera a representação dos acumuladores de inicialização após a conclusão da janela, com o limite inclusivo em `Ni` porque a próxima chamada ainda finaliza a janela nesse ponto. A projeção cobre o regime normal de sequência, antes de um eventual wrap de `frameCount` de 32 bits.
- DTX. Inclui as seis linhas de autocorrelação e escalas que avançam na próxima chamada e omite a sétima linha que será substituída. Serializa o estado de conforto e SID em vigor, além da energia e dos coeficientes observáveis pela API RFC3389. Após um quadro ativo, a próxima transição para ruído força emissão de SID e sobrescreve o estado de conforto anterior antes de consumi-lo. Esses campos são representados por zero nesse ponto. O estado de saída RFC3389 permanece explícito.

Cada registro tem 1.082 bytes no modo ativo e 1.825 bytes com VAD/DTX. Os valores usam a ordem de bytes nativa do host, como no estado do decoder. Compare no mesmo host. A equivalência se refere aos campos descritos e ao estado canônico do codec entre chamadas ao encoder. A projeção exclui scratch por quadro, conteúdo completo das alocações e caches experimentais mantidos fora do contexto bcg729.

## Verificação

Os testes simulados isolam divergência do encoder, truncamento idêntico nos dois braços e rejeição da opção em replay. O smoke nativo compara os registros do controle e da interpolação AVX2 em 13 chamadas, nos modos ativo e VAD. As medições e o gate com corpus real aguardam execução.
