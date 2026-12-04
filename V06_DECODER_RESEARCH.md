# Pesquisa do decoder

O filtro de síntese LPC processa dez taps e dois subquadros de 40 amostras por quadro. O tempo permanece sequencial em uma chamada. As lanes processam chamadas independentes. O ganho isolado de 4,74× do EXP-067 cobre apenas síntese LPC e transposições no benchmark histórico.

Para dados arbitrários, o oráculo usa acumulação e arredondamento módulo 2³², deslocamento aritmético de 12 e saturação para PCM16. Uma condição suficiente para evitar overflow no escalar upstream é `4096 * max(abs(excitação)) + 32768 * sum(abs(LPC)) <= INT32_MAX - 2048`. A integração exige validar essa semântica contra o bcg729 nos estados e entradas reais, pois o experimento original avaliou o oráculo modular isolado.

A primeira integração deve preparar excitação, LPC e pitch de um subquadro por contexto, aplicar síntese em lote e devolver as amostras ao histórico canônico antes do postfilter. O processamento de cada contexto segue a ordem normal de subquadros. O fallback atende lotes parciais no prazo corrente. O controle escalar por estágios separa o efeito da nova organização do efeito do AVX2. A persistência SoA será medida em ablação própria, com sincronização de estado ao trocar lanes ou usar o fallback.
