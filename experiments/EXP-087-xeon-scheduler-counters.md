# EXP-087 · Escalonamento e steal no Xeon

O EXP-077 encontrou violações de prazo com baixa CPU, inclusive ao isolar o temporizador em outra vCPU. A nova campanha mede o mesmo caminho de pacing com e sem trabalho calibrado. A colocação de dois workers na VM de um núcleo usa os dois irmãos SMT. Cada ensaio registra a afinidade efetiva e coleta os deltas de `/proc/stat`, PSI de CPU e `cpu.stat` do escopo Linux e dos ancestrais antes e depois do processo. A janela desses contadores inclui inicialização e aquecimento. PSI e cgroups ancestrais também incluem outros processos.

Use `tools/measure_research.py scheduler` com `lab-baseline` e repetições pareadas. Preserve frequência de chegadas e trabalho calibrado no contraste entre temporizadores. Compare violações de prazo, perdas, latência P99/P999 de despertar e fila, steal na CPU fixada e throttling do cgroup. Um delta zero ou um contador ausente deve ficar explícito, pois a VM pode esconder parte do tempo do hipervisor. A hipótese de interferência precisa de repetição suficiente para distinguir associação de causa.

Nenhuma carga de teste será reconhecida como sustentável até passar três repetições sem perda ou atraso e a confirmação de 30 minutos. A campanha usa somente os processos e escopos do laboratório.

## Pacing de voz com checksum por chamada

A primeira tentativa de confrontar B1 e C7 parou ao chegar a 40 chamadas. A execução em lote agrupou os dois quadros de cada pacote numa ordem diferente entre canais, alterando o hash por worker. Os dois braços entregaram 240.000 pacotes nesse par. O snapshot `c94be48` acumula os bytes da amostra por chamada no pacing e agrega os hashes em ordem fixa depois de medir CPU. O gate continua complementar ao trace completo de PCM, bitstream e estados. Os hashes do pacing anterior à correção usam outra ordem de agregação.

Na repetição no Xeon, GCC LTO portátil, voz inglesa, PCMA, ptime de 20 ms, um worker na CPU 0 e prioridade 15, todos os hashes coincidiram por carga. Os 18 ensaios mediram 60 s após 1 s de aquecimento e registraram zero perdas. Os dois braços excederam o prazo em pelo menos uma repetição em cada carga oferecida. A confirmação de 30 minutos exige triagem aprovada.

| Chamadas oferecidas | CPU mediana B1 / C7 | Pacotes atrasados B1, três repetições | Pacotes atrasados C7, três repetições |
|---:|---:|---:|---:|
| 20 | 7,42% / 7,29% | 164, 2, 82 | 0, 62, 40 |
| 40 | 12,76% / 12,14% | 156, 30, 142 | 8, 0, 212 |
| 80 | 23,69% / 21,96% | 16, 2.448, 294 | 160, 344, 1.728 |

O ensaio de voz mantém a capacidade sustentável indeterminada mesmo com folga de CPU. O ensaio sintético com contadores continua sendo a evidência separada de associação entre atrasos e steal. [Manifestos e logs das duas tentativas](evidence/exp-087-xeon-paced-checksum.zip)

## Diagnóstico no Xeon

O snapshot `2349966` completou 100 ensaios de escalonamento, cinco por configuração, 3 s de medição e 1 s de aquecimento. Os serviços permaneceram ativos. A topologia apresentou um núcleo físico e dois irmãos SMT. Os ensaios de dois workers usaram os irmãos. Não houve throttling nos deltas observáveis dos cgroups e as saídas registraram zero faltas.

Em duas das cem execuções houve atrasos, ambas com um worker, ptime de 20 ms e sem trabalho calibrado:

| Temporizador | Pacotes atrasados no ensaio | Steal na CPU 0 | PSI de espera de CPU, total da janela |
|---|---:|---:|---:|
| Busy | 964 | 83 de 448 ticks da CPU | 9,144 ms |
| Native | 40 | 8 de 450 ticks da CPU | 23,895 ms |

Uma execução sem atrasos registrou 84 ticks de steal somados nas CPUs fixadas. Os contadores agregam a janela inteira e deixam em aberto a relação temporal entre steal e cada atraso. Para um worker com chegadas escalonadas, as medianas de CPU foram 1,40% no temporizador nativo, 3,24% no adaptativo e 99,94% em busy. O adaptativo passou as cinco repetições curtas dessa configuração. Os atrasos do temporizador nativo ocorreram mesmo sem trabalho do codec, o que justifica separar o custo de wake-up da análise de capacidade. [Dados brutos](evidence/exp-087-xeon-scheduler-counters.zip)
