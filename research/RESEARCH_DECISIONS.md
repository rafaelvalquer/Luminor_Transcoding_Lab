# Decisões técnicas

- **Integração seletiva.** Documentos e protótipo autônomo recuperados em branch própria. A referência remota mantém a história e os itens pendentes. [Auditoria](../V06_BRANCH_AUDIT.md)
- **EXP-067 experimental.** A mediana histórica de 4,74× corresponde ao filtro de síntese LPC de oito canais em EPYC. O próximo gate é o decoder completo. [Integração](../V06_EXPERIMENT_INTEGRATION.md)
- **EXP-068 rejeitado para Phi densa.** A menor vazão observada e a ausência de código impedem promover ou reproduzir essa implementação. [Relatório histórico](../experiments/EXP-068-phi-prefix-avx2-triage.md)
- **B2 por arquitetura e carga.** A promoção depende de medir o pipeline e a capacidade sustentável com qualidade e estados preservados.
- **Recuperação v0.6.1.** Preservar a árvore medida de integração, reparar os cinco conflitos e exigir CI no commit candidato. Os seis diagnósticos UBSan upstream são registrados por operação. B0 continua upstream, com fixed-wrap em família própria. [Auditoria](../V061_INTEGRATION_RECOVERY.md)
- **EXP-081 experimental.** A triagem LTO portátil do Xeon isolou o resultado do braço que incorpora o resíduo. As ablações de aritmética modular e de composição com pares precedem a confirmação e uma eventual promoção. [Relatório](../experiments/EXP-081-postfilter-residual-avx2.md)
- **EXP-084 reprovado para promoção.** Os braços N=2, N=3 e N=4 passaram na interoperabilidade e falharam na margem ViSQOL para fala limpa em inglês e português. As três larguras ficam como referências experimentais. [Relatório](../experiments/EXP-084-fixed-g1-rcm-width.md)
