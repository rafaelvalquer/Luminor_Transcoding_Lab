# Luminor Transcoding Lab v0.4 · Fixed Codebook no Intel Xeon

## Resumo executivo

O Pulse Pairs Fused reduziu em **4,92%** a CPU por quadro de codificação no Xeon Platinum 8259CL, frente ao bcg729 original compilado com LTO portátil. O intervalo bootstrap pareado de 95% foi de **4,44% a 5,43%**. O throughput pareado aumentou **5,18%**. A série contém dez pares de 120 segundos com 15 segundos de aquecimento por execução.

O bcg729 original segue como B1. A avaliação da fundida inclui ainda codificação e decodificação simultâneas, os dois workers SMT e a capacidade em tempo real. A combinação de Phi indexada e correlação alvo–impulso AVX2 é a candidata adicional mais forte da triagem Ryzen em codificação.

## Decisão da versão 0.4.0

A versão publica as variantes como experimentos opt-in e mantém o bcg729 LTO portátil como B1. A promoção a B2 depende de completar a medição bidirecional e confirmar a capacidade em tempo real. O escopo da publicação é o laboratório, com o SBC seguindo na configuração atual.

## Código e hipóteses

O Fixed Codebook decide as posições de quatro pulsos pelo produto cruzado entre os quadrados das correlações e as energias. A v0.4 preserva a ordem de candidatos, o tratamento de energias não positivas e os empates estritos da implementação de referência. A [auditoria inicial](V04_FIXED_CODEBOOK_AUDIT.md) detalha os 820 produtos alvo–impulso, os 640 produtos nos prefixos Phi fora da diagonal, os 64 pares iniciais e as 256 combinações da etapa final.

| Experimento | Alteração |
|---|---|
| [EXP-060](experiments/EXP-060.md) | `tools/measure_research.py` e `tools/linux_lab.py` medem a voz com offsets reproduzíveis por fluxo, seleção de direção e colocação de workers. |
| [EXP-061](experiments/EXP-061.md) | `native/fused_phi.h` deixa de materializar os 64 pares entre as pistas 3 e 4. Os produtos que alimentam prefixos posteriores são mantidos. |
| [EXP-062](experiments/EXP-062.md) | `native/pulse_pairs_avx2.h` usa a máscara para adotar o primeiro par comprovadamente elegível. Com uma única coluna elegível evita também as escritas temporárias. |
| [EXP-063](experiments/EXP-063.md) | `native/fused_phi.h` separa 40 entradas diagonais e nove blocos por pares de pistas. Os dois blocos SIMD ficam prontos para a busca. |
| [EXP-064](experiments/EXP-064.md) | `native/compact_phi_offsets.h` permite consultar o layout compacto por uma tabela constante de índices e usa um zero compartilhado. |
| [EXP-065](experiments/EXP-065.md) | `native/fixed_target_avx2.h` calcula oito correlações alvo–impulso simultâneas sem redução horizontal por atraso. |
| [EXP-066](experiments/EXP-066.md) | `cmake/ResearchMatrix.cmake` combina Phi indexada e correlação de oito atrasos, preservando os braços individuais. |

`tools/prepare.py` aplica as variantes na árvore experimental gerada a partir da revisão fixada de bcg729. Os builds de referência continuam compilando a árvore original. `tools/measure_realtime_pair.py` testa os dois binários nas mesmas cargas e retoma a confirmação pela próxima carga inferior quando necessário.

## Desempenho prolongado no Xeon

A instância apresentou Debian 13, GCC 14.2 e o modelo Xeon Platinum 8259CL. Os CPUs lógicos 0 e 1 são irmãos SMT no mesmo núcleo. O teste físico fixou um worker no CPU 0 com 200 chamadas. Na bateria SMT, os dois workers usam 400 chamadas no total. A entrada PCMA provém do mesmo WAV LibriSpeech com SHA-256 `6496142efe7cbdbc434539a6e7454993a8294f951a1649ed7c36f13aadf7b7dc`. A ordem B1/fundida alterna por par. As duas builds usam O3 e LTO portátil. A configuração de produção do SBC e do PostgreSQL foi preservada durante a execução do laboratório.

| Série | B1 (µs/quadro) | Fundida (µs/quadro) | Economia pareada e IC95% | Quadros/s B1 → fundida |
|---|---:|---:|---:|---:|
| 1 worker, codificação | 19,984 | 19,001 | 4,92% [4,44%, 5,43%] | 50.033 → 52.620 |

Na série de codificação, média, desvio padrão amostral e coeficiente de variação de CPU foram 20,013 µs, 0,089 µs e 0,44% para B1 e 19,018 µs, 0,092 µs e 0,48% para a fundida. O P95 e o P99 entre repetições foram 20,156 e 20,170 µs no B1 e 19,161 e 19,180 µs na fundida. O arquivo `metrics.csv` conserva as execuções individuais. Os manifestos e resumos JSON registram as flags, compilador, SHA-256 dos executáveis, topologia, configuração, afinidade e estatísticas.

A sessão SSH inicial caiu depois de cinco pares completos do bidirecional com um worker. Esses cinco pares foram preservados. A retomada usa um processo remoto independente da conexão, repete a verificação SHA-256 dos binários e do WAV e continua a alternância no sexto par pela opção `--start-repetition`. O consolidado mantém a identificação de cada série bruta e permite verificar separadamente o ganho antes e depois da pausa.

O hardware virtual se identifica como `t3.micro` no Lightsail. A opção `--aws-full-cpu` remove a quota Linux do laboratório. O perfil disponível na VM não permite consultar `lightsail:GetInstanceMetricData` para medir o saldo de burst. O ambiente também não expõe PMU do núcleo nem frequência efetiva via `cpufreq`. As comparações descrevem as janelas observadas na VM. [Métricas de burst do Lightsail](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-viewing-instance-burst-capacity.html)

## Capacidade em tempo real

No EXP-060, a confirmação de 30 segundos com ptime de 20 ms, chegadas escalonadas, áudio bidirecional e um worker físico exigiu zero atrasos, zero faltas e até 85% de CPU. A 300 chamadas, B1 e fundida aprovaram uma e duas das três execuções, respectivamente. A 340 chamadas, aprovaram zero e uma. O P99 de serviço abaixo de 0,1 ms coexistiu com picos superiores a um segundo em despertar e fila. A causa dos picos permaneceu indeterminada. A economia de CPU por quadro e a capacidade de cumprir os prazos são avaliadas em ensaios distintos.

## Ryzen 9 5950X

Nas triagens Windows com MinGW GCC 16.2, voz e um worker físico, a fundida conseguiu ganhos de codificação repetidos frente a B1. O contraste da primeira comparação AVX2 foi inconclusivo. A Phi esparsa exigiu 5,07% mais CPU que a fundida. A estrutura compacta com cálculo de índices por acesso exigiu 17,42% mais CPU, efeito replicado em outra rodada. A tabela pré-calculada recuperou essa diferença e a combinação com a correlação AVX2 alcançou **5,36%** de economia ante B1 e **3,26%** ante a fundida no EXP-066. Os contrastes incrementais das ablações isoladas variaram entre as rodadas.

No Docker sobre o Ryzen, Debian 13 e GCC 14.2 testaram o mesmo WAV inglês e o mesmo LTO portátil. A colocação foi de um worker físico, com 200 chamadas e dez rodadas rotacionadas de oito segundos após dois segundos de aquecimento.

| Direção | B1 (µs/quadro) | Fundida (µs/quadro) | Combinada (µs/quadro) | Economia pareada fundida → combinada |
|---|---:|---:|---:|---:|
| Codificação | 11,655 | 11,384 | 10,828 | 4,94% [3,98%, 5,42%] |
| Bidirecional | 7,167 | 6,988 | 6,740 | 3,60% [3,20%, 4,36%] |

Frente a B1, a economia pareada da fundida foi 2,58% em codificação e 2,33% no bidirecional. Para a combinada, foi 6,94% [6,06%, 8,01%] e 5,71% [5,58%, 6,55%]. No bidirecional, a mediana de throughput foi de 139.519 para 148.346 quadros/s. Essa comparação alinha compilador e WAV entre as arquiteturas. O Ryzen rodou em Docker, e a duração em cada repetição foi menor que na campanha AWS. Registros em `results/docker-linux-amd-5950x/run-20261203T200614Z-860d11d3/output/`.

No Ryzen Windows com o corpus em português, dez rodadas de cinco segundos e dois segundos de aquecimento reproduziram a vantagem da combinada. Ela economizou 7,21% [5,26%, 9,12%] em codificação e 4,63% [1,02%, 6,23%] no bidirecional frente a B1. A fundida economizou 4,04% [2,86%, 5,81%] e 1,61% [−0,45%, 3,79%], respectivamente. Os ganhos pareados de throughput da combinada foram 6,63% e 5,91%. Todos os braços usaram o mesmo fingerprint `f0ab0b60a4056c6d`. Os registros estão em `results/windows-amd-5950x/v04-portuguese-throughput/`.

## Integridade de voz e estado

- O trace sintético de 21.504 quadros cobre silêncio, impulsos, ruído, amplitudes extremas, transições VAD/DTX e contextos independentes em 1, 4, 8, 13 e 16 canais. Os traces incluem payloads e PCM decodificado e foram comparados byte a byte.
- Foram conferidos 17.536 quadros de 17 séries oficiais ITU Annex A, com bcg729 como referência diferencial. Os ensaios Linux com Clang incluíram UBSan nas variantes e ASan nos adaptadores Annex A.
- A voz usada nos benchmarks tem 7.209 quadros de oito locutores do LibriSpeech. A validação foi ampliada para 18.495 quadros de 10 locutores do Multilingual LibriSpeech em português. A variante combinada preservou os payloads e o PCM de B1 nos dois conjuntos e o decoder ITU decodificou todos os payloads. [LibriSpeech](https://www.openslr.org/12/) · [Multilingual LibriSpeech](https://www.openslr.org/94/)
- O [EXP-055](experiments/EXP-055.md) investigou diferenças entre os próprios encoders bcg729 e ITU. A equivalência de cada otimização usa resultados de bcg729. A interoperabilidade confirma a decodificação nos dois sentidos com o ITU.

## Gargalos e hipóteses remanescentes

Phi percorre diagonais com dependência de prefixo, o que torna a organização da escrita tão importante quanto a contagem de operações. A versão de cálculo dinâmico mostra o custo do endereçamento. A versão indexada permite medir o efeito de reduzir esse custo. O filtro AVX2 ainda mantém dependência do incumbente entre linhas e pode gravar vetores temporários antes da seleção escalar.

No modelo Cascade Lake do LLVM MCA, o filtro isolado de oito pares exigiu 6 ciclos com AVX2 e 5 com uma sequência hipotética AVX-512F. Essa diferença isolada representa cerca de 0,13% do orçamento nominal de um quadro mesmo se ocorrer nas 64 linhas possíveis. Os resultados reais com outras larguras no pitch aparecem no [EXP-057](experiments/EXP-057.md). A variante combinada merece triagem no Xeon com o mesmo LTO e o mesmo corpus, seguida de confirmação prolongada apenas se superar a fundida.

## Evidências preservadas

- [JSON e CSV incluídos na versão 0.4.0](experiments/evidence/v0.4-results.zip), com a série Xeon de codificação completa, os cinco primeiros pares bidirecionais e os ensaios Ryzen e de integridade.

- Campanha Xeon em `results/aws-intel-8259cl/run-20261203T191843Z-28b4518a/`.
- Triagem original e testes de capacidade em `results/aws-intel-8259cl/run-20261203T152121Z-c9d4a46a/`.
- Assembly, blocos do LLVM MCA e registros de arquitetura em `results/aws-intel-8259cl/v04-audit/`.
- Os experimentos EXP-061 a EXP-066 indicam o local de cada manifesto, CSV, JSON individual, relatório de integridade e montagem do corpus.
