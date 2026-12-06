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

## Resultado do piloto

No contêiner Debian com somente loopback, A, B, C, D e a repetição de A entregaram 200 pacotes PCMA e 200 G.729 por execução, com voz real e ptime de 20 ms. Todos os hashes por pacote coincidiram nas duas direções e os números de sequência e timestamps avançaram sem lacunas. A verificação de SONAME e dos sete símbolos públicos passou e o mapa do processo confirmou a biblioteca de cada braço. Assim, neste corpus, a divergência histórica do EXP-080 deixou de aparecer ao manter a revisão Debian comum.

O [arquivo de evidência](evidence/exp-086-rtpengine-debian.zip) contém o manifesto de compilação, comandos e hashes, relatórios e logs por braço. A imagem local `luminor-transcoding-lab:rtpengine-v061` tem ID `sha256:fbf409c93b8877b2cb1d91a447c9b6be6052f3b0bb196a1dae25d1de07e6a6d4`.

## Extensão multichamada

O modo `--calls N` aceita de 2 a 16 chamadas no mesmo contêiner exclusivamente loopback. Cada chamada usa um segmento distinto dos arquivos de entrada. Os arquivos precisam fornecer N × `--packets` pacotes de 160 bytes PCMA e 20 bytes G.729. O piloto envia a cada 20 ms por chamada, com fases de envio escalonadas entre chamadas. Os sockets de mídia são não bloqueantes. O envio segue o relógio monotônico enquanto a recepção usa um seletor, sem aguardar uma resposta para enviar o próximo pacote. A continuidade RTP é exigida por chamada e direção.

Depois da primeira fase, o piloto apaga a chamada 0 e recria o mesmo identificador com novos sockets e SSRCs. A segunda fase repete os segmentos de entrada. Os payloads da chamada recriada precisam coincidir com os da primeira fase. As demais chamadas mantêm sockets, sequência e timestamps, preservando o estado entre fases. O relatório mede CPU do daemon, duração e atraso máximo de envio por fase e conserva os SHA-256 de payload por fase, chamada, direção e ordinal.

Execute A primeiro com `--calls 4 --packets 100` e os dois arquivos de entrada. Para B, C, D e a repetição de A, conserve os mesmos arquivos e parâmetros e passe `--reference-report <relatório-A.json>`. A comparação exige as mesmas contagens e hashes de entrada e informa o primeiro ordinal que divergir. Com `--calls 1`, o piloto continua operando com o formato de relatório original.

No mesmo contêiner Debian, o teste com duas e oito chamadas passou em A/B/C/D e no rollback. Cada braço entregou 100 pacotes por chamada, direção e fase. Foram 800 pacotes comparados por braço com duas chamadas e 3.200 com oito. Os hashes coincidiram por ordinal, incluindo a chamada recriada, e o teste confirmou a continuidade das sessões preservadas. O CPU do processo ficou entre 0,04 e 0,15 s por fase de aproximadamente 2 s. O maior atraso de envio foi 2,38 ms. A avaliação curta com SRTP foi concluída no EXP-104. Carga sustentada e acionamento do decoder em lote seguem pendentes. [Comandos, manifestos e logs do piloto multichamada](evidence/exp-086-rtpengine-multicall.zip) · [Piloto SRTP](EXP-104-rtpengine-sdes.md)

## Ponto de integração do decoder

Na versão 12.5.1.31, o handler de transcodificação associa o decoder ao contexto de SSRC. O caminho de decodificação passa um pacote ao `decoder_input_data_ptime`. O tipo G.729 percorre os quadros desse pacote, chama `bcg729Decoder` com o contexto daquele SSRC e entrega cada `AVFrame` à fila de saída. A destruição do handler libera o decoder. No processamento assíncrono, o RTPengine mantém referências aos handlers e serializa o início dos jobs de cada SSRC. [Handler, contexto e liberação](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/daemon/codec.c#L3563-L3720) · [Decodificação e agendamento](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/daemon/codec.c#L3997-L4063) · [Adaptador bcg729](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/lib/codeclib.c#L3241-L3281)

O poller processa um socket por callback. Trocar só a biblioteca conserva a chamada de uma lane. A fila assíncrona depende de `codec_num_threads`, opção ausente no piloto atual. Essa fila é o ponto a instrumentar para contar quantos SSRCs independentes já estão prontos quando um worker retira trabalho. O primeiro protótipo de agrupamento deve aceitar somente quadros ativos de 10 bytes já sequenciados, usar uma lane por contexto, processar o restante pelo caminho existente e distribuir o PCM de volta ao mesmo callback por SSRC. A fila deve fornecer jobs já elegíveis, com referências vivas, sem bloquear para encher o lote. Valide a ordem de quadros e timestamps por chamada, liberação normal de referências e igualdade com a saída do daemon original. [Poller de mídia](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/daemon/media_socket.c#L2786-L2845) · [Worker e condição para usar a fila](https://github.com/sipwise/rtpengine/blob/mr12.5.1.31/daemon/codec.c#L5441-L5531)
