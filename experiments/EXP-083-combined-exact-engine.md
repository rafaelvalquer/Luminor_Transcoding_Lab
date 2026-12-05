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
