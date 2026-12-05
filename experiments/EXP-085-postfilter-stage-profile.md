# EXP-085 · Perfil das etapas do pós-filtro

O EXP-081 mediu 499,26 ns por subquadro no pós-filtro completo do fixed-wrap e 484,69 ns com resíduo AVX2 no Ryzen Windows Native+LTO. A hipótese é que outra etapa do mesmo filtro domina depois da vetorização do resíduo. O ensaio mede resíduo, correlações e escolha de atraso, cálculo de energia, filtro de longo prazo, tilt, síntese de curto prazo, controle automático de ganho e atualização do histórico.

Configure a matriz de pesquisa com `-DLAB_RESEARCH_POSTFILTER_STAGES=ON`. Compile `lab-fixed-wrap-native-lto` e `lab-postfilter-residual-avx2-native-lto` no Ryzen, ou os sufixos `-lto` correspondentes no Xeon. A saída JSON apresenta contagem, tempo exclusivo e tempo inclusivo de cada fase. Cada subquadro deve registrar uma chamada de cada fase. Compare os hashes do PCM e os dois buffers de resíduo nos gates diferenciais de compilação.

Compare também o mesmo perfil com `LAB_RESEARCH_DECODER_PROFILE=ON` e `LAB_RESEARCH_POSTFILTER_STAGES=OFF` para estimar o efeito dos novos temporizadores. Usar voz inglesa, português e voz com ruído, com cada contraste em um worker e mesma afinidade. O código instrumentado serve para localizar gargalos. Conclusões de performance exigem o binário sem sondas.

## Perfil Ryzen Native+LTO

O commit `702c4d5` mediu três pares de 3 s, após 1 s de aquecimento, para cada entrada. Foram usados PCMA, um worker na CPU lógica 0, fala inglesa LibriSpeech, fala portuguesa MLS e a mesma amostra inglesa com ruído gaussiano a 20 dB. A mistura teve SNR medido de 20,000001 dB e zero amostras cortadas. Todos os oito contadores de fase registraram duas chamadas por quadro decodificado.

| Fase em C | Inglês ns/subquadro | Português ns/subquadro | Ruído a 20 dB ns/subquadro |
|---|---:|---:|---:|
| Resíduo AVX2 | 56,5 | 54,5 | 55,2 |
| Correlações e busca de atraso | 41,9 | 40,7 | 43,0 |
| Energia e normalização | 46,6 | 46,0 | 45,2 |
| Filtro de longo prazo | 46,6 | 45,6 | 44,8 |
| Tilt | 140,4 | 138,0 | 138,8 |
| Síntese de curto prazo | 208,5 | 206,7 | 205,9 |
| Controle de ganho | 131,2 | 123,5 | 126,1 |
| Histórico residual | 39,8 | 38,7 | 39,4 |

No inglês, o escopo pai mediu 1.404,4 ns por subquadro com oito sondas, frente aos 484,69 ns do perfil de escopo único do EXP-081. Os temporizadores alteram o custo absoluto. A ordem das três maiores fases se repetiu nas três entradas. A síntese de curto prazo aplica a mesma recorrência de dez taps, subtração, arredondamento Q12 e saturação que o LPC do decoder. Isso fundamenta testar a mesma primitiva de pares após separar o pós-filtro em preparação, síntese em lote e atualização de ganho. [Registros e hashes](evidence/exp-085-postfilter-stages.zip)
