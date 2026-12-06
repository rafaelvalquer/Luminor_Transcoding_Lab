# EXP-098 · Ciclo de vida dos contextos com histórico persistente

O trace padrão do laboratório cobre fala, SID, perda e reordenação de pistas. O EXP-098 acrescenta um trace de ciclo de vida com oito chamadas e duas sementes fixas. Em cada sequência de 48 lotes, fecha e recria duas vezes os contextos públicos de encoder e decoder, muda a ordem das pistas duas vezes e executa duas recuperações de perda pelo decoder escalar. Uma reabertura conserva a ordem do lote e a outra coincide com uma rotação. As perdas escalares mantêm a identidade de ponteiro e a posição da pista, embora avancem o histórico do contexto.

Antes de destruir um contexto, a sequência esvazia a estrutura de cache que guardava seu endereço. Ao avançar um contexto pela via escalar, invalida o histórico e preserva os endereços. A rotação sem reabertura testa a detecção automática de mudança de pistas. O trace exige novo preenchimento do cache para cada transição e reutilização nos lotes estáveis. A alocação após a reabertura segue o alocador da plataforma. O caso escalar fornece uma transição com endereço invariável sem depender da política do alocador.

## Critérios de aceitação

- Compare 768 quadros de fala e quatro perdas, byte a byte, com o executável upstream. Compare também o estado serializado do decoder após cada quadro, usando valores e offsets de buffers. O stream conserva a ordem de IDs de canal.
- Em AVX2, exija 84 reaproveitamentos e 12 preenchimentos de histórico, incluindo o início das duas sequências. O fallback escalar exige igualdade de saída e estado e zero eventos de cache.
- Confirme os hashes do trace regular e de seu estado contra a referência histórica do EXP-081. [Manifesto histórico do Xeon](evidence/exp-081-ablation.zip)

O CI compara o upstream, o histórico persistente isolado e a combinação com encoder otimizado e resíduo AVX2. O contraste combinado usa Fused no Linux e Indexed Target no Windows. Os artefatos `decoder-lifecycle-*` guardam o manifesto SHA-256. O CI compara traces e estados antes de gerar esse manifesto.

O modo `--lifecycle baseline OUTPUT DECODER_STATES` é opt-in. A cobertura de ciclo de vida usa VAD desligado. O trace regular continua cobrindo as transições de SID/CNG. O teste de ciclo de vida verifica conformidade diferencial de saída e de estado do decoder. Ele usa uma sequência determinística de um lote e não mede throughput, capacidade ou concorrência.
