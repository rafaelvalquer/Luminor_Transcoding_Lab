# Auditoria inicial da v0.4

## Fluxo e dependências

O Fixed Codebook recebe o alvo, o impulso e o resultado adaptativo. Por subquadro de 40 amostras, forma o alvo residual e calcula 40 correlações alvo–impulso em comprimentos de 40 a 1, totalizando 820 produtos. Normaliza essas correlações, separa o sinal e constrói a matriz Phi. A diagonal principal usa 40 quadrados acumulados. As outras 32 diagonais necessárias somam 640 produtos acumulados, pois os lags múltiplos de cinco são excluídos. O acumulador de cada lag é um prefixo. Uma célula intermediária pode deixar de ser armazenada, mas seu produto ainda alimenta as células seguintes.

A busca usa quatro passagens, com a quarta pista alternando entre 3 e 4. Cada passagem escolhe dois candidatos da primeira pista e verifica oito da segunda, totalizando 64 pares iniciais. A última etapa verifica 64 combinações por passagem, totalizando 256. O encoder preserva o candidato mais antigo em empates de produtos cruzados e usa o resultado para construir pulsos, parâmetros e a resposta filtrada.

| Trabalho por subquadro | bcg729 | Pulse Pairs Fused |
|---|---:|---:|
| Visitas às pistas para os dois máximos | 64 | 24 |
| Somas para formar a contribuição fixa da coluna | 512 | 64 |
| Produtos acumulados nas diagonais fora da principal | 640 | 640 |
| Valores copiados da matriz para os blocos SIMD | 0 | 128 |

As somas da coluna contam duas adições para combinar a diagonal e as interações com os dois pulsos fixados. O baseline faz esse trabalho em cada combinação. A versão com hoist o executa uma vez para cada coluna em cada passagem. São contagens do algoritmo em C. O GCC pode eliminar trabalho adicional no executável.

## Phi e movimentação de dados

`pulse-pairs-avx2` mantém o gerador de Phi original e empacota dois blocos de 8×8 depois de gerar a matriz. `pulse-pairs-fused` aplica escala e sinal durante a geração, escrevendo a célula simétrica imediatamente. O algoritmo evita a passagem separada de sinal pela metade inferior inteira, que percorre 820 células, incluindo 140 zeros e 40 células diagonais cujo sinal é sempre positivo. O empacotamento posterior lê 512 bytes logicamente espalhados e escreve 512 bytes contíguos. `pulse-pairs-direct` escreve os mesmos blocos durante as diagonais, com seleção adicional e dois layouts de destino. No EXP-059 essa escrita intercalada custou mais nos dois hosts.

A matriz completa ocupa 6.400 bytes. O assembly GCC conserva a inicialização por `rep stos` nos quatro builds. A auditoria dos acessos identificou 64 pares fora da diagonal entre as pistas 3 e 4 que podem deixar de ser materializados em uma próxima ablação. Na busca inicial, as track pairs são (2,3), (3,0), (2,4) e (4,0), com possível sentinela 0 para o primeiro pulso. Nas demais consultas, pelo menos um dos índices pertence às pistas 0, 1 e 2. Mesmo se um estado anterior de m2/m3 for preservado, o outro índice nessas consultas fica em 0–2. Uma eventual remoção deve manter as operações de prefixo necessárias para lags que também geram células usadas.

## Código gerado e plataforma

Os executáveis GCC 14.2 do EXP-059 mantiveram o mesmo LTO portátil. O símbolo `fixedCodebookSearch` tem 14.232 bytes em B1, 21.601 na variante AVX2, 20.861 na fundida e 19.180 na escrita direta. O helper AVX2 tem 468 bytes nas três variantes. No O3 sem LTO da mesma unidade, o GCC também especializa o helper e emite o gerador Phi com símbolo próprio. No binário LTO, o gerador fica integrado ao símbolo da busca. A menor função da escrita direta coexistiu com pior desempenho, portanto tamanho estático sozinho não explica o resultado.

Na fundida, a função reserva 8.216 bytes na pilha, além dos registradores salvos. No helper, os vetores de quadrados e energias vão para duas áreas de 32 bytes quando há candidatos remanescentes ou quando a poda exige o fallback. A leitura indexada desses vetores alimenta dois `imul` e a atualização serial do incumbente. O filtro rápido usa quatro `vpmuldq`, dois `vpcmpgtq`, permutações e máscaras. O estado do incumbente é dependência real entre linhas. É possível evitar reavaliar parte dos produtos depois da atualização, se a equivalência for demonstrada.

A VM apresenta duas threads SMT em um núcleo, com L1 de dados e instruções de 32 KiB cada, L2 de 1 MiB e L3 de 35,8 MiB. O espaço de Phi sozinho cabe na L1d, que também atende o estado do codec e os dados de outras cargas. Não há dispositivo de PMU de núcleo exposto, e `perf_event_paranoid` foi 3. A referência Skylake-X mede `vpcmpgtq ymm` como uma micro-op na porta 5, com latência de três ciclos e uma instrução por ciclo. Isso orienta a análise do filtro no Cascade Lake, sem medir a porta ou a frequência da VM. O EXP-057 documenta a exposição de AVX-512 e os limites de frequência observável. [Manual de otimização Intel](https://www.intel.com/content/www/us/en/developer/articles/technical/intel64-and-ia32-architectures-optimization.html) · [Medições de Abel e Reineke](https://uops.info/html-instr/VPCMPGTQ_YMM_YMM_YMM.html) · [ITU-T G.729](https://www.itu.int/rec/T-REC-G.729-201206-I/en)

Os disassemblies, hashes de binários e assembly O3 estão em `results/aws-intel-8259cl/v04-audit/`. A confirmação prolongada deve usar a variante fundida existente primeiro. As próximas ablações podem separar a eliminação das células entre pistas 3 e 4 da redução das escritas e da poda. Cada uma exige comparação bit-exact e um controle com as mesmas opções de compilação.

Salami et al. descrevem cinco pistas de oito posições, quatro pulsos, a seleção antecipada dos sinais e o armazenamento apenas das correlações necessárias. A função `Cor_h` da implementação oficial também organiza as correlações em nove blocos por par de pistas. Ela usa valores de 16 bits e operações próprias da implementação ITU. A variante experimental do laboratório conserva os valores de 32 bits e a aritmética de bcg729. [Artigo dos autores do G.729 Annex A](https://www.seas.ucla.edu/spapl/codecs/g729a1.pdf#page=5) · [Implementação oficial ITU-T](https://www.itu.int/rec/T-REC-G.729-201206-I/en)

A seleção estatística de pulsos mais fortes tem outra finalidade. O estudo de 2014 observou que o pulso com a maior contribuição individual pertencia ao vetor ótimo em cerca de 83% dos subquadros de seu corpus. A v0.4 exige que cada candidato descartado seja eliminado por uma desigualdade válida para a aritmética usada pelo encoder. Um limite seguro para um grupo com energias positivas combina o maior quadrado de correlação com a menor energia calculada do grupo. A poda ainda precisa economizar mais trabalho do que a formação desse limite. [Estudo de seleção de candidatos](https://link.springer.com/article/10.1186/s13636-014-0030-9)

## Estimativa estática para o filtro AVX-512

O LLVM MCA em modo Cascade Lake simulou 6,0 ciclos de throughput por máscara de oito pares para o trecho AVX2 do GCC e 5,0 para um trecho hipotético AVX-512F. No segundo, duas expansões de 32 para 64 bits preparam oito lanes para dois produtos vetoriais. A comparação gera diretamente um registrador de máscara. O modelo indicou pressão principalmente na porta 5 nas duas versões. Uma economia de um ciclo em cada uma das 64 linhas máximas por quadro corresponde a cerca de 0,13% do orçamento nominal de 49 mil ciclos de um quadro de codificação B1. Esse cálculo se restringe ao trecho, sem contar as dependências reais entre linhas, frequência, desvios, alimentação dos vetores e efeitos de SMT. O EXP-057 contém as medições físicas das três larguras no open-loop pitch. Os trechos da simulação e a pressão por porta estão em `results/aws-intel-8259cl/v04-audit/filter-*-mca.*`.
