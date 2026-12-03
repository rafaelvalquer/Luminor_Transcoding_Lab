# Próximos experimentos

| Questão | Evidência atual | Experimento de confirmação |
|---|---|---|
| Efeito de SMT | No Ryzen, a queda persistiu com processos independentes e corpus privado. No Xeon, a vantagem inicial de Pitch Parallel AVX2 não se repetiu em 60 ensaios de confirmação | Repetir com cargas bidirecionais e o mesmo nível de compilação. [EXP-057](experiments/EXP-057.md) |
| Custo do scheduler | Em 120 triagens sem codec, a espera híbrida evitou atrasos no Windows e o timer nativo cumpriu todos os prazos no Docker | Comparar timer nativo e híbrido com codec completo, isolar ptime e padrão de chegadas e confirmar as cargas sustentáveis com ensaios prolongados. [EXP-052](experiments/EXP-052.md) |
| Escolha de build | O LTO portátil foi o B1 de codificação em um worker no Xeon | Confirmar B1 em voz, carga bidirecional e tempo real. [EXP-057](experiments/EXP-057.md) |
| Busca algébrica | Phi Fused, Pulse Top2, Pulse Rows e Pulse Combined foram preservados. A busca de pares vetorizada passou a equivalência, com desempenho inconclusivo no Ryzen | Medir o custo de preparar os blocos compactos no Intel e testar uma geração de Phi que escreva os blocos diretamente. [EXP-055](experiments/EXP-055.md) |
| Pitch e AVX-512 | Quatro larguras SIMD foram executadas no Xeon. As larguras AVX-512 não passaram B1 em um worker | Testar `VPMADDWD` com dois tempos por lane, e avaliar builds portáteis LTO com o mesmo controle compilado. [EXP-054](experiments/EXP-054.md) · [EXP-057](experiments/EXP-057.md) |
| SoA persistente | O histórico de LPC em SoA passou o trace nos três ambientes. MC8 economizou 3,35% frente ao controle multicanal no Ryzen. No Xeon, MC16 teve o menor custo SoA e ainda ficou 10,01% atrás do B1 em CPU por quadro | Experimentar manter em SoA o estado do pré-processamento para escrever as novas amostras diretamente na janela. [EXP-056](experiments/EXP-056.md) |
| Qualidade | As novas variantes preservaram o bcg729 em 17.536 quadros Annex A e 7.209 quadros LibriSpeech. Houve intercâmbio de payloads nos dois sentidos com a implementação ITU | Localizar as diferenças entre janela, autocorrelação e Levinson e ampliar a avaliação para fala em outros idiomas e avaliação perceptual. [EXP-055](experiments/EXP-055.md) |

A promoção requer comparação com B0 e B1 no Intel/Linux nos cenários em que a variante será usada. A transferência e o build na AWS foram validados. O PMU da VM e uma medição direta da frequência efetiva continuam indisponíveis.
