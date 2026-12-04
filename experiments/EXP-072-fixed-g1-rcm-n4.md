# EXP-072 · Fixed-G1-RCM com N=4

A aproximação ordena posições pela contribuição singleton `d²/Φii`. O melhor singleton fixa uma das quatro pistas lógicas. Nas outras três, a busca avalia as quatro melhores posições de cada pista em 64 combinações completas. A quarta pista lógica reúne as duas pistas físicas alternativas. O protótipo compartilha o cálculo de Φ, sinais e empacotamento com o código existente. Para energia nula ou negativa, usa a busca original. [Fundamentação e referência científica](../V06_MATHEMATICAL_RESEARCH.md)

O oráculo independente confirmou 4.096 subquadros aleatórios e casos dirigidos de empate, wrap e energia degenerada. No trace sintético de 21.504 quadros, a build LTO mudou 12.598 payloads e 14.806 quadros de PCM frente ao bcg729. Esses números caracterizam a aproximação. A medição de qualidade e a interoperabilidade fornecem evidência separada.

## Protocolo de qualidade definido antes das medições

O teste usa fala por locutor do LibriSpeech em inglês e do Multilingual LibriSpeech em português, ambas CC BY 4.0. Cada clipe limpo e sua versão com ruído gaussiano determinístico a 20 dB alimentam os dois encoders. O mesmo decoder bcg729 reconstrói os dois sinais, com reamostragem idêntica de 8 para 16 kHz. Para o ruído, o SNR e qualquer clipping são registrados. A referência de escuta é o original limpo.

O resultado é triado por ViSQOL v3 em modo de fala. A margem pré-especificada é −0,10 MOS-LQO no limite inferior unilateral de 95% da média pareada, com bootstrap por locutor dentro de cada condição e idioma. Cada célula requer pelo menos dez locutores. Diferenças individuais abaixo de −0,30 são registradas. Esta é uma triagem objetiva com modelo de banda larga, aplicada a sinais telefônicos reamostrados. Qualquer promoção exige também escuta controlada e interoperabilidade completa. [ViSQOL](https://github.com/google/visqol/releases/tag/v3.3.3)

Uma medição bidirecional deverá usar os mesmos payloads G.729 de entrada nos dois braços. Os dados de qualidade usam os payloads próprios de cada encoder. Resultados de tempo e qualidade seguem pendentes.
