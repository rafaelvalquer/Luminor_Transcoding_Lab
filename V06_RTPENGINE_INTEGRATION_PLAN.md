# Integração RTPengine em ambiente isolado

Monte duas instâncias de referência no laboratório com a mesma revisão de RTPengine e do codec. Identifique a ABI da biblioteca, o ciclo de vida dos contextos e as cópias entre o pacote RTP e os buffers de PCM. Use um gerador de tráfego próprio ou autorizado, um receptor de referência e fluxos separados por direção. Compare RTPengine original, B1 e um B2 quando ele estiver homologado no laboratório.

Mantenha codecs, ptime, afinidade, uso de SRTP, perfis de jitter e perda constantes. Registre CPU do processo inteiro, P95/P99, faltas e erros de saída. Exercite a troca para a biblioteca original no laboratório e preserve a imagem e o manifesto que reproduzem o rollback. A configuração, licença e validação de entradas na implantação real dependem das condições do SBC.

## Inventário inicial

O binário instalado no Xeon é RTPengine `12.5.1.31-1`. `ldd` resolve `libbcg729.so.0` e o pacote instalado é `1.1.1-3+deb13u1`. O inventário `--codecs` registra PCMA, PCMU, G729 e G729a com encode e decode disponíveis. A verificação consultou o binário e o gerenciador de pacotes. O ensaio de tráfego usará uma instância própria em contêiner, com o NG vinculado ao loopback e o modo userspace. [Transcoding G.729 no RTPengine](https://github.com/sipwise/rtpengine/blob/master/docs/transcoding.md)

O primeiro contraste de ABI deve usar a mesma versão do daemon e bibliotecas com SONAME e símbolos públicos conferidos por `readelf` e `nm -D`. A seleção de biblioteca deve valer apenas para o processo isolado. As variantes de encoder substituem o estágio interno sem mudar a API por canal. Já a síntese em lote exige integrar o agrupamento de contextos no chamador para executar o kernel de oito lanes.

O piloto em Docker cumpriu os gates de ABI, continuidade RTP e rollback. O pacote Debian e o upstream compilado com LTO divergiram no hash da saída G.729. A comparação com revisão Debian idêntica e flags controladas está pendente. [EXP-080](experiments/EXP-080-rtpengine-loopback-abi.md)
