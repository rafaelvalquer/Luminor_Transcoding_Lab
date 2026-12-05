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
- **EXP-092 encerrado para o piso baseado em h[0].** O limiar por passagem inteira previu descarte em 0,0069% das passagens elegíveis em EN e 0,3343% em PT. [Relatório](../experiments/EXP-092-whole-pass-bound.md)
