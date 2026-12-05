# EXP-083 · Composição exata de encoder e decoder

A campanha usa Pulse Pairs Fused no Xeon e Pulse Pairs Indexed Target no Ryzen. O encoder de cada arquitetura compõe as mesmas opções que sua variante isolada. O codec de referência permanece bcg729 upstream. A matriz mede as combinações diretamente, com PCM, bitstream e estado canônico comparados ao upstream antes da medição.

| Braço | Família ou configuração |
|---|---|
| B1 | bcg729 com o melhor controle validado na plataforma |
| C1 | `pulse-pairs-fused` ou `pulse-pairs-indexed-target` |
| C2 | `decoder-batch-avx2-pairs` |
| C3 | `postfilter-residual-avx2` |
| C4 | C1 com sufixo `-decoder-pairs` |
| C5 | C1 com sufixo `-residual` |
| C6 | `postfilter-residual-avx2-pairs` |
| C7 | C1 com sufixo `-decoder-pairs-residual` |
| C8 | C1 com sufixo `-decoder-persistent-residual` |

O controle `fixed-wrap-decoder-pairs` executa a mesma síntese de C2 na árvore de C6. O contraste com esse controle isola o resíduo de C6. C4/C1, C5/C1, C7/C4, C7/C5 e C8/C7 isolam os componentes sob as mesmas flags. C7/C6 mede o efeito do encoder na combinação. A série de LTO portátil mantém as flags de compilação do runner equivalentes. Native+LTO mantém o runner histórico de B1 e o runner com IPO da árvore fixed-wrap. O tempo de encode, decode e bidirecional é registrado separadamente.

A triagem inicial usa cinco pares, um worker físico, 200 chamadas PCMA, ptime de 20 ms e a mesma voz LibriSpeech inglesa do EXP-081. A confirmação longa avalia somente os candidatos que a triagem selecionar. A vazão sem pacing é uma métrica distinta de capacidade sustentável.

## Triagem Xeon com GCC LTO portátil

A build limpa `92ea296` reproduziu 21.504 quadros e 41.438.208 bytes de estado canônico nos dez braços, incluindo a ablação de fixed-wrap com pares. C7 e C8 executaram 1.625 lotes AVX2 no gate e C8 registrou 800 reutilizações de histórico. Nos cinco ensaios bidirecionais, C8 reutilizou histórico em todos os seus lotes completos após o aquecimento.

| Braço | CPU encode µs/quadro | CPU decode µs/quadro | CPU bidirecional µs/quadro | Vazão bidirecional quadros/s | Economia pareada bidirecional vs B1 |
|---|---:|---:|---:|---:|---:|
| B1 | 19,760 | 4,456 | 12,218 | 81.836 | Referência |
| C1 | 18,794 | 4,454 | 11,724 | 85.281 | 4,03% |
| C2 | | 4,111 | 12,029 | 83.112 | 1,36% |
| C3 | | 4,165 | 12,087 | 82.721 | 0,91% |
| C4 | 18,695 | 4,110 | 11,511 | 86.854 | 5,70% |
| C5 | 18,905 | 4,161 | 11,592 | 86.253 | 5,03% |
| C6 | | 3,830 | 11,886 | 84.119 | 2,60% |
| C7 | 18,706 | 3,816 | 11,331 | 88.238 | 7,14% |
| C8 | 18,722 | 3,779 | 11,318 | 88.338 | 7,39% |
| fixed-wrap e pares | | 4,115 | 11,984 | 83.423 | 1,72% |

Cada rodada mediu 5 s depois de 2 s de aquecimento, com afinidade na CPU lógica 0 e inversão de ordem. C8 economizou 15,26% de CPU no decode. A diferença bidirecional entre C7 e C8 foi menor que a diferença entre ambos e B1. A confirmação deve medir os três braços juntos em dez rodadas de 120 s. [Dados brutos e manifestos](evidence/exp-083-xeon-triage.zip)

## Triagem Ryzen Windows com GCC Native+LTO

Os dez braços passaram no mesmo trace de PCM, bitstream e estado. O contraste usou 200 chamadas PCMA, um worker fixo, cinco rodadas de 5 s e 2 s de aquecimento. O manifesto da build registra `92ea296` e o hash do diff local. A grade Native+LTO conserva a diferença de IPO do runner entre o B1 histórico e a árvore fixed-wrap.

| Braço | CPU encode µs/quadro | CPU decode µs/quadro | CPU bidirecional µs/quadro | Economia pareada bidirecional vs B1 |
|---|---:|---:|---:|---:|
| B1 | 11,090 | 2,361 | 6,850 | Referência |
| C1 | 10,588 | 2,363 | 6,514 | 5,12% |
| C2 | | 2,144 | 6,457 | 4,55% |
| C3 | | 2,323 | 6,782 | −0,62% |
| C4 | 10,673 | 2,170 | 6,300 | 5,88% |
| C5 | 10,550 | 2,324 | 6,619 | 3,37% |
| C6 | | 2,120 | 6,631 | 2,97% |
| C7 | 10,656 | 2,104 | 6,435 | 5,84% |
| C8 | 10,759 | 2,101 | 6,666 | 2,97% |
| fixed-wrap e pares | | 2,168 | 6,792 | 1,19% |

C7 gastou 0,55% mais CPU que C4 no contraste pareado bidirecional. C8 gastou 1,77% mais que C7. Esses resultados exploratórios priorizam C4 no próximo ensaio de prazos e mantêm C7 como alternativa para confirmação. A comparação apresenta o comportamento medido no Windows e não determina o melhor conjunto no Docker. [Dados brutos e manifestos](evidence/exp-083-ryzen-triage.zip)

## Confirmação bidirecional no Xeon

O snapshot limpo `9ec84df` mediu dez rodadas com B1, C7 e C8. Cada braço rodou por 120 s após 15 s de aquecimento, com LTO portátil, 200 chamadas PCMA, ptime de 20 ms, mesmo WAV e um worker na CPU lógica 0. O gate conferiu PCM, bitstream e estado contra bcg729 antes do benchmark.

| Braço | CPU mediana µs/quadro | Vazão mediana quadros/s | Economia pareada de CPU vs B1, IC95% |
|---|---:|---:|---:|
| B1 | 12,327 | 81.108 | Referência |
| C7 | 11,450 | 87.324 | 6,90% [6,65%, 7,56%] |
| C8 | 11,426 | 87.501 | 7,46% [7,05%, 7,77%] |

C8 poupou 0,51% de CPU frente a C7 na mediana pareada, com IC95% de −0,32% a 0,73%. O ganho isolado do cache ficou inconclusivo. C7 é o candidato inicial para o próximo ensaio Xeon com pacing. Ambas as combinações permanecem experimentais até verificar prazos, ocupação e estabilidade. [Dados brutos da confirmação](evidence/exp-083-xeon-confirmation.zip)
