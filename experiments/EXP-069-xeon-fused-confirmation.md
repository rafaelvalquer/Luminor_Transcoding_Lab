# EXP-069 · Pulse Pairs Fused no Xeon com um e dois workers

**Hipótese** — A economia observada em codificação com voz persiste numa série prolongada e no bidirecional, com controle da afinidade e do efeito de SMT.

**Controle** — bcg729 original com O3 e LTO portátil é B1 neste contraste. O EXP-057 estabeleceu o B0 O3 sem LTO em 20,398 µs/quadro e o B1 em 19,726 µs/quadro de codificação, com corpus sintético. O contraste atual usa fala e mantém as opções de compilação comuns aos dois braços.

## Método

Xeon Platinum 8259CL, Debian 13, GCC 14.2 e build `2b76a1e`. PCMA, WAV LibriSpeech com SHA-256 `6496142efe7cbdbc434539a6e7454993a8294f951a1649ed7c36f13aadf7b7dc`, 120 s por execução e 15 s de aquecimento. Dez pares com ordem invertida a cada repetição em cada cenário. Um worker usa CPU 0 e 200 chamadas. Dois workers usam CPUs 0 e 1, irmãos SMT, e 400 chamadas. Cgroups sem quota local. O controle é comparado somente dentro da mesma configuração.

A coleta verificou o número de pares, duração, alternância, hashes, afinidade, corpus e contagens de direções de transcoding. A série bidirecional de um worker foi interrompida por perda de SSH após o quinto par. A retomada em processo remoto independente manteve os mesmos binários e WAV. Os blocos antes e depois da pausa tiveram economias medianas de 3,93% e 4,24%.

## Resultado

| Série | B1 (µs/quadro) | Fundida (µs/quadro) | CPU pareada, IC95% | Throughput B1 → fundida | Razão pareada de throughput |
|---|---:|---:|---:|---:|---:|
| 1 worker encode | 19,984 | 19,001 | 4,92% [4,44%, 5,43%] | 50.033 → 52.620 | 1,0518× |
| 1 worker bidirecional | 12,385 | 11,881 | 4,16% [3,66%, 4,33%] | 80.729 → 84.155 | 1,0434× |
| 2 workers SMT encode | 37,763 | 32,582 | 13,71% [12,86%, 14,11%] | 52.932 → 61.343 | 1,1590× |
| 2 workers SMT bidirecional | 20,613 | 19,881 | 3,58% [3,47%, 3,65%] | 96.963 → 100.547 | 1,0373× |

As colunas de CPU e throughput mostram medianas entre repetições. O intervalo pareado usa bootstrap. O CV de CPU da codificação SMT foi de 0,91% em B1 e 0,07% na fundida. No bidirecional SMT foi de 0,14% e 0,06%. A fração de steal agregada na janela retomada foi de 0,12%. A VM não expõe contadores de núcleo ou a frequência efetiva. Estes dados mostram o efeito na topologia exposta, sem atribuir a diferença de codificação a um mecanismo microarquitetural.

## Decisão

O ganho de CPU foi confirmado nos quatro cenários de throughput. Mantenha Pulse Pairs Fused como candidato experimental até verificar cumprimento dos prazos em ensaio próprio. Os resultados completos estão no workspace em `results/aws-intel-8259cl/run-20261203T191843Z-28b4518a/`. [Pacote de matrizes, JSON e CSV](evidence/exp-069-xeon.zip)
