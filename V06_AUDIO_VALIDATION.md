# Validação de áudio e estado

As referências v0.4 têm 21.504 quadros de trace sintético, 17.536 de Annex A, 7.209 de voz LibriSpeech em inglês e 18.495 de voz MLS em português. Os artefatos diferenciais foram revisados para PCM e bitstream onde aplicável. A validação separa o bcg729 de referência, a implementação ITU e os resultados de interoperabilidade. [Dados e metodologia](V04_RESULTS.md)

Para EXP-067 no decoder inteiro, teste sequência contínua por lane, reatribuição de canal, lotes parciais, quadros ativos, SID, silêncio e erasure. Compare PCM, histórico de síntese e estados relevantes com a referência. Use ASan e UBSan nas builds aplicáveis. Para Fixed-G1-RCM, fixe antes da medição o corpus, a métrica perceptual licenciada e a margem. Registre mudanças de bitstream mesmo quando a interoperabilidade passar.

O EXP-071 completou o trace sintético com comparação de estados, Annex A e voz licenciada nos mesmos corpora v0.4. O microkernel passou ASan e UBSan estritos. O trace do codec completo sob UBSan em recuperação repetiu os mesmos seis diagnósticos upstream nas três builds. [Dados e cobertura de qualidade](experiments/EXP-071-decoder-batched-synthesis.md)
