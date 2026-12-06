# EXP-103 · Atraso antes da espera e retorno da política de espera

No EXP-088, fila e despertar tinham percentis próximos com 6.000 chamadas e 16 workers. O campo histórico de despertar acumula o atraso no retorno da política, inclusive quando uma fase já chegou ao ponto de espera com o prazo vencido. O EXP-103 expõe esses dois casos. [EXP-088](EXP-088-ryzen-realtime-capacity.md)

## Protocolo

Acione `--diagnose-wake 1` em `--mode realtime`. O resultado inclui `wake_diagnostics` para o conjunto e para cada worker. O denominador é uma amostra por fase não vazia de cada worker, dentro da janela de admissão, inclusive quando a fase contém vários pacotes ou batches.

| Campo | Definição |
|---|---|
| `scheduled_phases` | Fases não vazias previstas na janela. |
| `visited_phases` | Fases que chegaram à política de espera. |
| `unvisited_phases` | Fases previstas que ficaram sem amostra quando a execução atingiu o limite de drenagem. |
| `already_due` | O relógio antes da política já marcava o instante previsto ou um instante posterior. A amostra é esse atraso anterior. |
| `started_before_due` | O relógio antes da política marcava um instante anterior ao previsto. A amostra é o atraso do retorno, com zero para retornos em dia. |
| `returned_late_phases` e `returned_on_time_phases` | Divisão exata das fases que iniciaram a política antes do instante previsto. |

As duas classes mostram P50, P99, P99,9, máximo e contagem de overflow na resolução do histograma existente. Percentis e máximo ficam nulos para uma classe vazia. Os percentis gerais vêm dos histogramas reunidos. As contagens gerais somam as contagens por worker. O runner verifica se o total visitado cabe no plano e, quando a telemetria está ativa, se ele coincide com o total observado pela métrica histórica.

O relógio anterior à espera é lido depois da preparação inicial da fase. Uma amostra em `already_due` pode refletir execução anterior, preempção ou a transição do aquecimento. A outra classe mede o retorno da política de espera, que pode incluir spin, atraso de despacho e o caso em que o prazo vence logo após a leitura inicial. O diagnóstico funciona também com `--telemetry 0`. Com o diagnóstico desabilitado, o runner conserva os campos anteriores e usa apenas as leituras de relógio e os histogramas que já existiam.

O retorno tardio da política começa no primeiro instante depois do horário previsto da fase. O critério de prazo por pacote permanece no horário previsto mais um ptime.

## Validação e decisão

`tests/bench_metrics.py` verifica as identidades de contagem com ptime de 20 ms e de 30 ms, aquecimento, fases deslocadas por worker e telemetria ligada e desligada. O teste também confere a ausência dos novos campos na configuração padrão e a rejeição em throughput. Passou em Linux GCC, Linux Clang e Windows MinGW. A revisão independente conferiu as fronteiras de classificação e os denominadores. [CI do protótipo](https://github.com/rafaelvalquer/Luminor_Transcoding_Lab/actions/runs/47592794731)

O próximo ensaio P7 deve alternar as políticas nativa e híbrida com a mesma carga e repetir o contraste com as fases dos workers deslocadas. Para estimar a perturbação da instrumentação, compare também pares com o diagnóstico desligado. As medidas nativas ficam pendentes enquanto os hosts executam as campanhas em curso. O contraste avalia o mecanismo dos atrasos em fase. A capacidade sustentável continua sujeita aos critérios de perda, prazo e CPU.
