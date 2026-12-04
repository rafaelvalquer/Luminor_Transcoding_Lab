# EXP-080 · RTPengine PCMA/G.729 e troca de biblioteca em loopback

RTPengine `12.5.1.31-1` em contêiner Debian 13 com `--network none`. O mesmo processo userspace recebeu um offer PCMA e um answer G.729 pelo protocolo NG em loopback. Cada braço processou 100 pacotes por direção com ptime de 20 ms, payloads G.729 válidos congelados e PCMA sintético determinístico. O runner verificou o tipo e tamanho do payload, sequência, avanço de timestamp e a biblioteca carregada em `/proc`.

O primeiro braço usou libbcg729 `1.1.1-3+deb13u1` do pacote Debian. O segundo usou bcg729 upstream `1.1.1` compilado com GCC 14.2, O3 e LTO, no mesmo contêiner, com `LD_LIBRARY_PATH` definido somente para o daemon de teste. O SONAME foi `libbcg729.so.0` e o conjunto de símbolos dinâmicos exportados coincidiu. Um terceiro processo usou o caminho original e reproduziu os dois hashes do primeiro braço.

Os três braços entregaram os 100 pacotes de cada direção. A saída PCMA foi idêntica. A saída G.729 da biblioteca LTO diferiu do pacote Debian. O pacote Debian inclui uma alteração em `LP2LSPConversion.c` e flags próprias de hardening. O ensaio mudou revisão e compilação ao mesmo tempo. A próxima comparação precisa compilar a mesma revisão Debian com e sem LTO, mantendo as demais flags, para isolar o efeito. [Pacote-fonte Debian](https://deb.debian.org/debian/pool/main/b/bcg729/)

**Decisão** — A prova de ABI, transporte e rollback passou. A troca de biblioteca ainda precisa de validação de bitstream com fala e do teste com carga, jitter, perda e SRTP. Os tempos de CPU de uma chamada têm resolução insuficiente para comparação. [Pacotes, logs e hashes](evidence/exp-080-rtpengine-loopback.zip)
