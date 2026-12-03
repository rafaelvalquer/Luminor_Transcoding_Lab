# Próximos experimentos

| Questão | Evidência atual | Experimento de confirmação |
|---|---|---|
| Efeito de SMT | No Ryzen, a queda de throughput persistiu com processos independentes e corpus privado em 90 medições sincronizadas | Medir outros pares L3 com controle de frequência e contadores de hardware. No Xeon, comparar cada vCPU isolada com as duas juntas em janela autorizada |
| Custo do scheduler | Em 120 triagens sem codec, a espera híbrida evitou atrasos no Windows e o timer nativo cumpriu todos os prazos no Docker | Comparar timer nativo e híbrido com codec completo, isolar ptime e padrão de chegadas e confirmar as cargas sustentáveis com ensaios prolongados. [EXP-052](experiments/EXP-052.md) |
| Escolha de build | Validação byte a byte e caracterização de código gerado | Repetir Native, LTO e PGO com corpus de treino e avaliação distintos e confirmar o intervalo pareado de CPU por quadro no Intel |
| Busca algébrica | A fusão Phi teve ganho em O3 no Ryzen. A busca de dois máximos, o acesso por linha e a combinação preservaram a saída, com ganhos inconclusivos em Native+LTO no sintético e na voz | Medir os passes da matriz e a busca por pista com contadores de hardware disponíveis no alvo. Repetir com um corpus de voz mais amplo |
| AVX-512 e SoA persistente | A VM expõe AVX-512F/BW/VL. O ganho de integração permanece desconhecido | Medir hotspots no Intel, escolher uma primitiva com prova de precisão e comparar escalar, AVX2, AVX-512VL e 512 bits sob as mesmas condições |
| Qualidade | O `fixed-wrap-o3` reproduziu o bcg729 em 17.536 quadros Annex A, sob UBSan estrito no Docker. O controle da ITU decodificou os payloads do bcg729 e a igualdade com os vetores de referência divergiu nas 17 séries | Localizar a primeira divergência de parâmetros entre implementações, avaliar áudio real licenciado e prolongar os testes de estado |

A promoção requer comparação com B0 e B1 no Intel/Linux. A sincronização remota, a janela para saturação e a disponibilidade de profiling na VM são dependências dessa etapa.
