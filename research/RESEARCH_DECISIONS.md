# Decisões técnicas

- **Integração seletiva.** Documentos e protótipo autônomo recuperados em branch própria. A referência remota mantém a história e os itens pendentes. [Auditoria](../V06_BRANCH_AUDIT.md)
- **EXP-067 experimental.** A mediana histórica de 4,74× corresponde ao filtro de síntese LPC de oito canais em EPYC. O próximo gate é o decoder completo. [Integração](../V06_EXPERIMENT_INTEGRATION.md)
- **EXP-068 rejeitado para Phi densa.** A menor vazão observada e a ausência de código impedem promover ou reproduzir essa implementação. [Relatório histórico](../experiments/EXP-068-phi-prefix-avx2-triage.md)
- **B2 por arquitetura e carga.** A promoção depende de medir o pipeline e a capacidade sustentável com qualidade e estados preservados.
- **Recuperação v0.6.1.** Preservar a árvore medida de integração, reparar os cinco conflitos e exigir CI no commit candidato. Os seis diagnósticos UBSan upstream são registrados por operação. B0 continua upstream, com fixed-wrap em família própria. [Auditoria](../V061_INTEGRATION_RECOVERY.md)
- **EXP-081 experimental.** O braço D passou no gate exato e confirmou ganho bidirecional no Xeon. O resultado autoriza avançar para a matriz de composição. Promoção a B2 exige medir prazos, ocupação real e capacidade sustentável. [Relatório](../experiments/EXP-081-postfilter-residual-avx2.md)
- **EXP-082 preservado como resultado negativo.** A cobertura do certificado atingiu 100% nos corpora conferidos. Retirar o teste por linha elevou o custo pareado de encode em 1,22% na triagem. [Relatório](../experiments/EXP-082-pulse-gram-positive.md)
- **EXP-083 segue em pesquisa por arquitetura.** C7 confirma ganho no Xeon e será testado sob pacing. C4 lidera a triagem Windows. O efeito isolado do histórico persistente no bidirecional Xeon ficou inconclusivo. [Relatório](../experiments/EXP-083-combined-exact-engine.md)
- **EXP-090 candidato para lotes incompletos.** A síntese parcial preservou os estados do decoder e economizou CPU no throughput com quatro e seis chamadas por lote. A validação de carga e prazos segue na campanha de tempo real. [Relatório](../experiments/EXP-090-partial-decoder-synthesis.md)
- **EXP-084 reprovado para promoção.** Os braços N=2, N=3 e N=4 passaram na interoperabilidade e falharam na margem ViSQOL para fala limpa em inglês e português. As três larguras ficam como referências experimentais. [Relatório](../experiments/EXP-084-fixed-g1-rcm-width.md)
- **EXP-091 experimental.** Reusar a síntese em pares no pós-filtro para oito chamadas, com o histórico no contexto canônico e um limite conservador para a acumulação em `int32_t`. O custo líquido do pipeline caiu na triagem Ryzen frente ao controle em pares. Comparar diretamente com B1 e validar prazos antes de promoção. [Relatório](../experiments/EXP-091-batched-postfilter-synthesis.md)
- **EXP-092 encerrado para o piso baseado em h[0].** O limiar por passagem inteira previu descarte em 0,0069% das passagens elegíveis em EN e 0,3343% em PT. [Relatório](../experiments/EXP-092-whole-pass-bound.md)
- **EXP-096 reprovado para promoção.** N=5 passou na interoperabilidade e falhou na margem de não inferioridade ViSQOL de fala limpa em inglês e português. A largura fica disponível para pesquisa. [Relatório](../experiments/EXP-096-fixed-g1-rcm-n5.md)
- **EXP-094 experimental.** Os testes diferenciais passaram nas três plataformas. Meça o custo dos lotes parciais e do encoder combinado antes de avançar. [Protocolo](../experiments/EXP-094-partial-postfilter-synthesis.md)
- **EXP-095 experimental.** A distribuição de fases reduziu CPU nos três pares PCMA com o mesmo binário e teve resultados mistos de prazo. Um ensaio distribuído perdeu 636 pacotes. Nenhum braço avançou para a confirmação. [Resultados](../experiments/EXP-095-worker-phase-offsets.md)
- **EXP-097 validado como primitiva.** O oráculo inclui o ganho final e o bypass por lane. O custo líquido depende da integração com síntese e dispersão. [Protocolo](../experiments/EXP-097-postfilter-agc-recurrence.md)

- **EXP-093 confirma B1 por carga.** LTO portátil permanece B1 bidirecional no Xeon. Native+PGO é a referência de decode na grade com voz. A síntese de curto prazo segue para a composição e medição de prazos. [Relatório](../experiments/EXP-093-xeon-voice-pgo.md)

- **EXP-099 separa PGO e ISA.** O PGO portátil liderou o decode entre os quatro controles testados. O efeito bidirecional frente a LTO portátil ficou inconclusivo. [Relatório](../experiments/EXP-099-portable-pgo.md)

- **EXP-100 experimental.** O AGC AVX2 preservou PCM, bitstream e estado no Xeon e reduziu CPU na triagem. A composição e os prazos seguem em pesquisa. [Relatório](../experiments/EXP-100-batched-postfilter-agc.md)

- **EXP-102 como variante experimental.** O oráculo, os traces e a revisão matemática passaram. O contraste com voz vai isolar o efeito do kernel e medir o resultado contra B1. [Protocolo](../experiments/EXP-102-adaptive-fractional-interpolation.md)

- **EXP-103 como diagnóstico opt-in.** A classe que já chegou com a fase devida teve cauda maior em todas as células instrumentadas. Os testes a 4.000 chamadas tiveram atrasos mesmo com folga de CPU e zero perdas. O custo da instrumentação ficou inconclusivo. [Resultados](../experiments/EXP-103-wake-diagnostics.md)

- **EXP-088 concluiu a triagem de 6.000 a 10.000 chamadas.** C4 consumiu menos CPU nos dois codecs. Prazos impediram que uma carga PCMA ou PCMU passasse para 30 minutos. O próximo teste isola a distribuição de fases. [Resultados](../experiments/EXP-088-ryzen-realtime-capacity.md)

- **EXP-104 validado em loopback.** A autenticação, o conteúdo dos pacotes e a recriação passaram com RTP e SRTP para as bibliotecas A/B/C/D e o rollback. A contagem de SSRCs prontos e a capacidade sustentada seguem na fila. [Resultados](../experiments/EXP-104-rtpengine-sdes.md)

- **EXP-101 confirmou economia no throughput bidirecional do Xeon.** A síntese parcial de curto prazo usa menos CPU que B1 e C7 nas rodadas balanceadas. A avaliação sob pacing segue aberta. [Resultados](../experiments/EXP-101-xeon-balanced-confirmation.md)
