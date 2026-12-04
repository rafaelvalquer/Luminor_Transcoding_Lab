# Multicore e SMT

O Xeon disponível expõe um núcleo com dois irmãos SMT. As séries de um worker usam CPU 0 e 200 chamadas. As séries de dois workers usam CPUs 0 e 1 e 400 chamadas ao todo. [EXP-069](experiments/EXP-069-xeon-fused-confirmation.md)

| Direção | Speedup SMT B1 | Speedup SMT Pulse Pairs Fused | Economia de CPU contra B1 com SMT |
|---|---:|---:|---:|
| Encode | 1,058× | 1,166× | 13,71% |
| Bidirecional | 1,201× | 1,195× | 3,58% |

O speedup usa a razão das medianas entre as duas colocações. Em ambas o número de núcleos físicos apresentados é um. Os efeitos de SMT e de reutilização compartilhada são específicos da VM e desta carga.

No Ryzen, a matriz de pesquisa deve separar 1, 2, 4, 8 e 16 núcleos físicos de 24 e 32 workers com uso de SMT. Em 2–8 workers, compare colocação concentrada e distribuída entre CCDs com o mesmo corpus e chamadas por worker. Registre CPUs efetivamente selecionadas, P95/P99, prazos e vazão. Use `throughput(N)/throughput(1)` para speedup e o número físico correspondente para eficiência física.

Na primeira série Ryzen, com afinidade manual, a eficiência física bidirecional em 16 workers foi de 89,6% no bcg729 e 89,3% em Indexed Target. O SMT completo acresceu 16,62% e 15,93% de throughput sobre 16 workers. Em oito workers, a colocação num CCD e a distribuída foram próximas. [EXP-078](experiments/EXP-078-ryzen-ccd-smt.md)

As séries com deadlines no Xeon ficaram sem carga aprovada para a confirmação de 30 minutos. Os números de scaling do Ryzen medem throughput sem pacing. A próxima série de capacidade exige registrar afinidade efetiva, distribuição do P99, preempção e violações de prazo por repetição. [EXP-074](experiments/EXP-074-xeon-realtime-confirmation.md) · [EXP-077](experiments/EXP-077-xeon-jitter-policy.md)
