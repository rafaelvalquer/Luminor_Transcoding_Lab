# EXP-088 · Capacidade sustentável multicore no Ryzen

Os ganhos de throughput do EXP-078 e a composição do EXP-083 identificam candidatos para um teste com prazos. Cada par usa o mesmo corpus de voz, 20 ms por pacote, PCMA bidirecional, 200 chamadas por worker na referência de vazão e afinidade idêntica para ambos os braços. A campanha sob pacing usa cargas oferecidas explícitas.

Na triagem de capacidade, compare B1 e o candidato exato com 6.000, 7.000, 8.000, 9.000 e 10.000 chamadas. Faça três repetições alternadas de 120 s por carga com aquecimento de 15 s. Comece com 16 workers em núcleos físicos. Execute separadamente as colocações SMT e automática, escolhendo CPUs explícitas quando houver exigência de distribuição por CCD. Registre CPU por worker, P99/P999, latência máxima, prazos e perdas.

Passe uma carga somente quando cada repetição entregar todos os pacotes sem violações e respeitar o limite de CPU em todos os workers. Submeta a maior carga aprovada a uma confirmação de 1.800 s. Sem carga aprovada, registre o menor ponto que falhou e o motivo observado.

`tools/measure_realtime_pair.py` aceita `--workers`, `--affinity`, `--cpus`, `--screen-seconds 120`, `--warmup 15`, `--confirm-seconds 1800` e `--confirm-repetitions 1`. Use `--law pcma` e `--law pcmu` em execuções separadas. C4 foi escolhido como primeiro braço Ryzen com base na triagem do EXP-083.

Após confirmar que o processo interrompido terminou, repita o comando com `--resume` e o mesmo diretório de saída. O runner confere o manifesto, recria o resumo a partir dos logs concluídos e executa os braços que faltam. Mudanças nos executáveis, no WAV ou na configuração exigem um novo diretório.
