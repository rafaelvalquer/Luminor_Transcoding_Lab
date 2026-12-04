# Integração RTPengine em ambiente isolado

Monte duas instâncias de referência no laboratório com a mesma revisão de RTPengine e do codec. Identifique a ABI da biblioteca, o ciclo de vida dos contextos e as cópias entre o pacote RTP e os buffers de PCM. Use um gerador de tráfego próprio ou autorizado, um receptor de referência e fluxos separados por direção. Compare RTPengine original, B1 e um B2 quando ele estiver homologado no laboratório.

Mantenha codecs, ptime, afinidade, uso de SRTP, perfis de jitter e perda constantes. Registre CPU do processo inteiro, P95/P99, faltas e erros de saída. Exercite a troca para a biblioteca original no laboratório e preserve a imagem e o manifesto que reproduzem o rollback. A configuração, licença e validação de entradas na implantação real dependem das condições do SBC.
