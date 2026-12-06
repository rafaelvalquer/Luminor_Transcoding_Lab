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

## Ensaio a 4.000 chamadas

O Ryzen executou 24 ensaios PCMA bidirecionais com o mesmo binário Native+LTO e corpus do EXP-095, 16 CPUs físicas e ptime de 20 ms. As oito combinações de temporizador nativo ou híbrido, fases coincidentes ou distribuídas e diagnóstico ligado ou desligado apareceram em cada uma das três rodadas. Cada ensaio durou 30 s após 5 s de aquecimento. O manifesto conserva a ordem executada e os argumentos do runner.

Cada ensaio entregou os 12 milhões de pacotes esperados com o mesmo checksum. O pico de CPU de um worker em toda a campanha foi 43,23%. Todos os ensaios tiveram violações de prazo, entre 818 e 48.738 pacotes. As 12 execuções instrumentadas visitaram todas as fases programadas. Os valores de P99 são medianas dos três ensaios para cada célula instrumentada.

| Temporizador | Fases | P99 do atraso antes da espera | P99 do atraso de retorno ao iniciar a espera em dia |
|---|---|---:|---:|
| Nativo | Coincidentes | 22,7 ms | 0,6 ms |
| Nativo | Distribuídas | 36,5 ms | 0,5 ms |
| Híbrido | Coincidentes | 27,5 ms | 0,7 ms |
| Híbrido | Distribuídas | 47,7 ms | 0,4 ms |

As fases que já chegaram ao ponto de espera com prazo vencido foram de 0,70% a 5,35% das fases visitadas por ensaio instrumentado, incluindo chegadas exatamente no horário previsto na mesma classe. A diferença de CPU média ao ligar o diagnóstico teve medianas por célula entre −2,04 e +1,19 ponto percentual. A variação de sinal e das caudas deixa inconclusivo o custo da instrumentação e a escolha de temporizador. A classe de chegada tardia reúne fila anterior, preempção e outros atrasos até a leitura do relógio e orienta a investigação desses fatores. [Métricas e ordem dos 24 ensaios](evidence/exp-103-ryzen-wake.zip)
