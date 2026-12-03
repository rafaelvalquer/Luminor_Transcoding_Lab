# Próximos experimentos

| Questão | Evidência atual | Experimento de confirmação |
|---|---|---|
| Efeito de SMT | No Ryzen, a queda de throughput persistiu com processos independentes e corpus privado em 90 medições sincronizadas | Medir outros pares L3 com controle de frequência e contadores de hardware. No Xeon, comparar cada vCPU isolada com as duas juntas em janela autorizada |
| Custo do scheduler | Wake P99 mediano de 18 ms com sleep padrão no scheduler isolado | Comparar timer nativo e híbrido, variar ptime e ordem de chegadas, medir CPU e repetir a busca com confirmação prolongada |
| Escolha de build | Validação byte a byte e caracterização de código gerado | Repetir Native, LTO e PGO com corpus de treino e avaliação distintos e confirmar o intervalo pareado de CPU por quadro no Intel |
| Busca algébrica | A fusão de sinais e gravações de Phi economizou 1,08% frente ao controle O3 no Ryzen, com equivalência integral. O ganho sob Native+LTO segue inconclusivo | Medir os passes da matriz sob o compilador alvo e testar um layout por pista que reduza endereçamento e preserve os critérios de desempate |
| AVX-512 e SoA persistente | A VM expõe AVX-512F/BW/VL. O ganho de integração permanece desconhecido | Medir hotspots no Intel, escolher uma primitiva com prova de precisão e comparar escalar, AVX2, AVX-512VL e 512 bits sob as mesmas condições |
| Qualidade | O `fixed-wrap-o3` reproduziu o bcg729 em 17.536 quadros Annex A, sob UBSan estrito no Docker. O controle da ITU decodificou os payloads do bcg729 e a igualdade com os vetores de referência divergiu nas 17 séries | Localizar a primeira divergência de parâmetros entre implementações, avaliar áudio real licenciado e prolongar os testes de estado |

A promoção requer comparação com B0 e B1 no Intel/Linux. A sincronização remota, a janela para saturação e a disponibilidade de profiling na VM são dependências dessa etapa.
