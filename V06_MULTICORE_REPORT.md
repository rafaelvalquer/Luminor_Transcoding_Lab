# Multicore e SMT

O Xeon disponível expõe um núcleo com dois irmãos SMT. As séries de um worker usam CPU 0 e 200 chamadas. As séries de dois workers usam CPUs 0 e 1 e 400 chamadas ao todo. A campanha em andamento conserva os resultados das duas colocações em relatórios separados.

No Ryzen, a matriz de pesquisa deve separar 1, 2, 4, 8 e 16 núcleos físicos de 24 e 32 workers com uso de SMT. Em 2–8 workers, compare colocação concentrada e distribuída entre CCDs com o mesmo corpus e chamadas por worker. Registre CPUs efetivamente selecionadas, P95/P99, prazos e vazão. Use `throughput(N)/throughput(1)` para speedup e o número físico correspondente para eficiência física.
