# EXP-104 · PCMA/G.729 com SRTP SDES no RTPengine

O piloto negocia `RTP/SAVP` e `AES_CM_128_HMAC_SHA1_80` nas duas pernas pela interface NG. A suíte usa uma chave mestra de 16 bytes, um salt de 14 bytes e uma tag de autenticação de 10 bytes. Cada ponta recebe uma chave de envio efêmera e usa uma sessão libSRTP de recepção a partir do SDP devolvido pelo daemon. A sessão de recepção autentica e decifra cada pacote antes de medir continuidade e calcular o SHA-256 do payload RTP. [RTPengine 12.5.1.31](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/docs/ng_control_protocol.md) · [pylibsrtp 0.12.0](https://github.com/aiortc/pylibsrtp/tree/0.12.0)

O piloto exige uma interface de rede exclusivamente loopback e aceita somente o transporte, endereço, portas de mídia e suíte esperados. No modo SRTP, o daemon envia seus logs para descarte, o processo desabilita core dumps locais e os diagnósticos de negociação omitem o SDP. O relatório registra perfil, suíte, versão da biblioteca, hashes dos payloads em claro e contagens por fase. Um pacote rejeitado pela biblioteca, inclusive por replay, entra em `authentication_failures` e reprova o gate de exatidão. O piloto cobre RTP de áudio.

A imagem de laboratório adiciona `python3-pylibsrtp=0.12.0-1` sobre a imagem Debian do EXP-086. [Pacote Debian](https://packages.debian.org/trixie/python3-pylibsrtp) · [Controle Debian do RTPengine](EXP-086-rtpengine-debian-controls.md)

```sh
docker build -f docker/rtpengine-srtp.Dockerfile -t luminor-transcoding-lab:rtpengine-srtp .
docker run --rm --network none -v "<checkout>:/work:ro" -v "<inputs>:/inputs:ro" -v "<evidence>:/evidence" \
  luminor-transcoding-lab:rtpengine-srtp python3 /work/tools/rtpengine_lab.py \
  --calls 2 --packets 100 --pcma-input /inputs/voice.pcma --g729-input /inputs/voice.g729 \
  --output /evidence/plain
docker run --rm --network none -v "<checkout>:/work:ro" -v "<inputs>:/inputs:ro" -v "<evidence>:/evidence" \
  luminor-transcoding-lab:rtpengine-srtp python3 /work/tools/rtpengine_lab.py \
  --calls 2 --packets 100 --pcma-input /inputs/voice.pcma --g729-input /inputs/voice.g729 \
  --srtp --reference-report /evidence/plain/report.json --output /evidence/secure
```

O contraste RTP/SRTP exige os mesmos hashes de daemon e biblioteca, os mesmos arquivos e os mesmos parâmetros de pacing. A comparação de payload usa fase, chamada, direção e ordinal. A sequência exige que a exclusão retorne sucesso sem aviso e confirma pelo comando `list` que somente as chamadas preservadas seguem ativas. A primeira chamada então é recriada com novos sockets, SSRCs e chaves. As chamadas restantes mantêm seus sockets, chaves e estado SRTP durante a transição. Repita com oito chamadas. O contraste A/B/C/D e a repetição de A com o mesmo transporte podem usar as bibliotecas distintas do EXP-086. [Comandos NG delete e list](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/docs/ng_control_protocol.md#delete-message)

## Resultados com voz em loopback

A imagem Debian 13 isolada executou duas e oito chamadas em RTP e SRTP com as bibliotecas A, B, C e D e uma repetição de A para conferir reversão. A rede do contêiner permaneceu desabilitada. Cada ensaio enviou 100 pacotes por direção, chamada e fase. As duas fases compararam 800 hashes por ensaio com duas chamadas e 3.200 com oito, totalizando 40.000 verificações nos 20 ensaios. Todos os hashes de payload coincidiram por ordinal, incluindo os pacotes autenticados e decifrados. Os pares RTP e SRTP usaram o mesmo daemon e a mesma biblioteca. A repetição de A carregou o mesmo hash de A.

O comando `list` confirmou a exclusão da primeira sessão antes de cada recriação. Todas as fases preservaram as demais sessões e tiveram zero falhas de autenticação, faltas, duplicatas ou descontinuidades. O contêiner compilou B/C/D a partir dos mesmos três arquivos-fonte já registrados no EXP-086, conferidos por SHA-256. A extração Debian emitiu aviso de chave de assinatura ausente no contêiner.

| Chamadas | P99 de envio até recepção em RTP | P99 de envio até recepção em SRTP |
|---:|---:|---:|
| 2 | 1,677–4,422 ms | 1,596–2,329 ms |
| 8 | 0,222–2,972 ms | 0,513–3,356 ms |

Os intervalos são os extremos entre fases e bibliotecas nessa amostra curta. A CPU do daemon e o maior atraso de envio estão no arquivo de evidência. O piloto confirma interoperabilidade e recriação. Capacidade sustentada e agrupamento de SSRCs no decoder ainda exigem ensaios específicos. [Hashes e métricas RTP/SRTP](evidence/exp-104-rtp-srtp-controls.zip)
