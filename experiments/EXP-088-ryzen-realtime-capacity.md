# EXP-088 · Capacidade sustentável multicore no Ryzen

Os ganhos de throughput do EXP-078 e a composição do EXP-083 identificam candidatos para um teste com prazos. Cada par usa o mesmo corpus de voz, 20 ms por pacote, PCMA bidirecional, 200 chamadas por worker na referência de vazão e afinidade idêntica para ambos os braços. A campanha sob pacing usa cargas oferecidas explícitas.

Na triagem de capacidade, compare B1 e o candidato exato com 6.000, 8.000 e 10.000 chamadas. Faça três repetições alternadas de 60 s por carga. Comece com 16 workers em núcleos físicos. Execute separadamente as colocações SMT e automática, escolhendo CPUs explícitas quando houver exigência de distribuição por CCD. Registre CPU por worker, P99/P999, latência máxima, prazos e perdas.

Passe uma carga somente quando cada repetição entregar todos os pacotes sem violações e respeitar o limite de CPU em todos os workers. Submeta a maior carga aprovada a uma confirmação de 1.800 s. Sem carga aprovada, registre o menor ponto que falhou e o motivo observado.

`tools/measure_realtime_pair.py` mantém as opções antigas e aceita `--workers`, `--affinity`, `--cpus`, `--screen-seconds 60`, `--confirm-seconds 1800` e `--confirm-repetitions 1`. A escolha do candidato e os ensaios esperam os efeitos combinados do EXP-083.
