# EXP-085 · Perfil das etapas do pós-filtro

O EXP-081 mediu 499,26 ns por subquadro no pós-filtro completo do fixed-wrap e 484,69 ns com resíduo AVX2 no Ryzen Windows Native+LTO. A hipótese é que outra etapa do mesmo filtro domina depois da vetorização do resíduo. O ensaio mede resíduo, correlações e escolha de atraso, cálculo de energia, filtro de longo prazo, tilt, síntese de curto prazo, controle automático de ganho e atualização do histórico.

Configure a matriz de pesquisa com `-DLAB_RESEARCH_POSTFILTER_STAGES=ON`. Compile `lab-fixed-wrap-native-lto` e `lab-postfilter-residual-avx2-native-lto` no Ryzen, ou os sufixos `-lto` correspondentes no Xeon. A saída JSON apresenta contagem, tempo exclusivo e tempo inclusivo de cada fase. Cada subquadro deve registrar uma chamada de cada fase. Compare os hashes do PCM e os dois buffers de resíduo nos gates diferenciais de compilação.

Compare também o mesmo perfil com `LAB_RESEARCH_DECODER_PROFILE=ON` e `LAB_RESEARCH_POSTFILTER_STAGES=OFF` para estimar o efeito dos novos temporizadores. Usar voz inglesa, português e voz com ruído, com cada contraste em um worker e mesma afinidade. O código instrumentado serve para localizar gargalos. Conclusões de performance exigem o binário sem sondas.
