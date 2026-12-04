# EXP-072 · Fixed-G1-RCM com N=4

A aproximação ordena posições pela contribuição singleton `d²/Φii`. O melhor singleton fixa uma das quatro pistas lógicas. Nas outras três, a busca avalia as quatro melhores posições de cada pista em 64 combinações completas. A quarta pista lógica reúne as duas pistas físicas alternativas. O protótipo compartilha o cálculo de Φ, sinais e empacotamento com o código existente. Para energia nula ou negativa, usa a busca original. [Fundamentação e referência científica](../V06_MATHEMATICAL_RESEARCH.md)

O oráculo independente confirmou 4.096 subquadros aleatórios e casos dirigidos de empate, wrap e energia degenerada. No trace sintético de 21.504 quadros, a build LTO mudou 12.598 payloads e 14.806 quadros de PCM frente ao bcg729. Esses números caracterizam a aproximação. A medição de qualidade e a interoperabilidade fornecem evidência separada.

## Protocolo de qualidade definido antes das medições

O teste usa fala por locutor do LibriSpeech em inglês e do Multilingual LibriSpeech em português, ambas CC BY 4.0. Cada clipe limpo e sua versão com ruído gaussiano determinístico a 20 dB alimentam os dois encoders. O mesmo decoder bcg729 reconstrói os dois sinais, com reamostragem idêntica de 8 para 16 kHz. Para o ruído, o SNR e qualquer clipping são registrados. A referência de escuta é o original limpo.

O resultado é triado por ViSQOL v3 em modo de fala. A margem pré-especificada é −0,10 MOS-LQO no limite inferior unilateral de 95% da média pareada, com bootstrap por locutor dentro de cada condição e idioma. Cada célula requer pelo menos dez locutores. Diferenças individuais abaixo de −0,30 são registradas. Esta é uma triagem objetiva com modelo de banda larga, aplicada a sinais telefônicos reamostrados. Qualquer promoção exige também escuta controlada e interoperabilidade completa. [ViSQOL](https://github.com/google/visqol/releases/tag/v3.3.3)

Em Annex A, a aproximação alterou 7.908 dos 8.276 quadros de encode e reproduziu todo o PCM do bcg729 ao decodificar os vetores oficiais. Nos corpora históricos de voz, alterou 7.177 de 7.209 payloads em inglês e 18.322 de 18.495 em português. O ITU decodificou todos os payloads produzidos. Os testes de interoperabilidade continuam distintos do teste perceptual.

Foram renderizados 24 clipes, de 12 locutores ingleses e dez portugueses, com 28.914 quadros por condição. As versões ruidosas ficaram a 20 dB de SNR com erro máximo inferior a 0,001 dB, sem clipping. Dois clipes ingleses novos com menos de três segundos foram substituídos por clipes dos mesmos locutores antes da pontuação. Os dados de qualidade usam os payloads próprios de cada encoder. A pontuação perceptual está pendente.

## Throughput inicial no Ryzen

Dez rodadas com quatro braços alternados, 5 s medidos após 2 s de aquecimento, Ryzen 5950X, um worker físico, GCC 16.2, PCMA, 200 chamadas e LTO portátil. A medição dos dois sentidos e a de encode usaram os mesmos payloads congelados de entrada em todos os braços e o mesmo WAV inglês.

| Direção | bcg729 LTO | Fused LTO | Fixed-G1-RCM LTO | Economia vs bcg729 (IC95%) | Throughput vs bcg729 |
|---|---:|---:|---:|---:|---:|
| Encode | 11,444 µs | 11,070 µs | 10,809 µs | 5,03% [4,61%, 6,83%] | +5,13% |
| Bidirecional | 6,963 µs | 6,738 µs | 6,606 µs | 5,65% [2,93%, 6,21%] | +5,66% |

Os ganhos se aplicam ao controle portátil desta grade. A comparação com Native+LTO e o teste perceptual ainda são necessários para decidir se a aproximação merece avanço. [Registros, configuração, corpus e hashes](evidence/exp-072-fixed-g1-rcm.zip)
