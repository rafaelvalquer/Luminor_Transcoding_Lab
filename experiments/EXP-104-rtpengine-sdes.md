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

O contraste compara hashes por fase, chamada, direção e ordinal utilizando os mesmos arquivos e parâmetros de pacing. A sequência apaga e recria a primeira chamada com novo par de sockets, novos SSRCs e novas chaves. As chamadas restantes mantêm seus sockets, chaves e estado SRTP durante a transição. Repita a comparação com oito chamadas e, em uma execução posterior, com as variantes A/B/C/D do EXP-086 e a repetição de A.

**Estado.** Protótipo em revisão. A negociação com o daemon, a comparação dos hashes com voz real e o comportamento sob carga aguardam execução em contêiner.
