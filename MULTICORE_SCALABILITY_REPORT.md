# Escalabilidade multicore

## Windows AMD Ryzen 9 5950X

Triagem com baseline bcg729 1.1.1, GCC 16.2, corpus sintético PCMA, seed 174, ptime de 20 ms, transcoding bidirecional, um segundo de aquecimento e três segundos por medição. Foram três repetições por cenário, com ordem invertida na segunda repetição. As CPUs fixadas foram verificadas pelo runner. As duas CPUs lógicas SMT foram `0:0` e `0:1`. Os dois núcleos físicos foram `0:0` e `0:2`, no mesmo grupo e cache L3.

| Workers e afinidade | Chamadas totais | Mediana quadros/s | Mediana µs CPU/quadro |
|---|---:|---:|---:|
| 1 · físico | 200 | 132.436 | 7,118 |
| 2 · irmãos SMT | 200 | 169.801 | 11,441 |
| 2 · irmãos SMT | 400 | 170.896 | 11,456 |
| 2 · núcleos físicos | 200 | 273.149 | 7,131 |
| 2 · núcleos físicos | 400 | 276.705 | 7,162 |
| 2 · sem afinidade | 400 | 276.809 | 7,188 |

Para carga constante por worker, a eficiência mediana pareada `throughput₂ / (2 × throughput₁)` foi de 65,1% em SMT. A v0.2 mediu cerca de 61,7% entre um e dois workers com afinidade lógica consecutiva. Essa colocação é suficiente para reproduzir uma queda de magnitude semelhante na máquina local. Com dois núcleos físicos o throughput ficou próximo do dobro do controle de um worker. A eficiência mediana pareada acima de 100% nessa triagem reflete a variação do controle de um worker entre cerca de 128 mil e 137 mil quadros/s.

A comparação controla a carga em duas formas, mantendo constante o total de chamadas e mantendo constante a carga por worker. O custo por quadro ficou próximo de 11,4 µs nos dois cenários SMT e de 7,1 µs nos dois cenários físicos. O ensaio identifica a colocação como variável relevante. Faltam contadores de hardware para atribuir a diferença a portas de execução, cache ou frequência efetiva. As três repetições caracterizam a triagem. A medição é de saturação em memória.

Dados e configuração em [summary.json](results/windows-amd-5950x/topology-20261203T024010Z-bb1aaabb/summary.json), [metrics.csv](results/windows-amd-5950x/topology-20261203T024010Z-bb1aaabb/metrics.csv) e [manifest.json](results/windows-amd-5950x/topology-20261203T024010Z-bb1aaabb/manifest.json).

### Confirmação com processos independentes

Foram dez repetições sincronizadas em cada combinação de processo e afinidade. As três formas de execução ficaram perto de 175 mil quadros/s em SMT e de 283 a 285 mil quadros/s em dois núcleos com o mesmo L3. Em dois núcleos com L3 distintos, os processos independentes elevaram o throughput pareado em 1,08% frente ao processo compartilhado. O teste confirma que o efeito principal de SMT persiste ao separar os processos ou isolar o corpus. A pequena diferença entre L3 neste par exige medições com outros pares físicos e contadores de hardware. [EXP-049](experiments/EXP-049.md)

## Intel Cascade Lake na AWS

O Xeon Platinum 8259CL da VM Debian 13.8 foi confirmado por SSH. As duas vCPUs compartilham um núcleo na topologia apresentada pelo KVM. A VM expõe AVX2 e AVX-512F/DQ/CD/BW/VL. O ambiente tem 939 MiB de RAM e o acesso a profiling de hardware é limitado pelos mecanismos do host e do convidado. Os serviços do agente e da API do SBC e o PostgreSQL estavam ativos durante a descoberta. As medições de saturação e a homologação AVX-512 seguem pendentes.
