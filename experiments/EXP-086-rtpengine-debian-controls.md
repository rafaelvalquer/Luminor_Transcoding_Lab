# EXP-086 · Controles Debian do RTPengine

O EXP-080 observou diferença no G.729 de saída entre a biblioteca empacotada no Debian e uma revisão upstream com LTO. A nova ablação fixa a revisão Debian `1.1.1-3+deb13u1` a partir do pacote-fonte e separa flags, LTO e otimização.

| Braço | Build no contêiner |
|---|---|
| A | libbcg729 original do pacote instalado |
| B | Mesma revisão e patches Debian com hardening, GCC e flags de compilação do pacote |
| C | Mesmo B com LTO |
| D | Mesmo C com fixed-wrap e resíduo AVX2, incluindo fallback escalar |

`tools/build_rtpengine_codec_controls.py` verifica os hashes dos três arquivos do pacote-fonte e compara SONAME e símbolos de cada biblioteca com A. O manifesto registra os flags, compilador, caminhos e hashes. O piloto `tools/rtpengine_lab.py` confirma diretamente pelo processo qual biblioteca foi carregada antes de registrar os hashes dos payloads. Use o mesmo G.729 empacotado e o mesmo PCMA A-law para os quatro braços. O relatório por pacote permite localizar o primeiro desvio além dos hashes por direção. Uma repetição de A depois de D verifica rollback.

O piloto roda em contêiner com somente loopback. A biblioteca de D conserva a interface do decoder por chamada. Para avaliar síntese LPC multicanal, o chamador precisa agrupar contextos independentes sem adiar a entrega. Isso requer uma campanha própria do RTPengine e verificação de que o caminho em lote foi executado.

Os builds, a comparação RTP dos quatro braços e o teste de carga ainda precisam rodar.
