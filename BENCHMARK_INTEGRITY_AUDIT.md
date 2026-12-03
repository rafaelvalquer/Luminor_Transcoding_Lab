# Auditoria das medições v0.3

## Arquitetura

O CMake compila o bcg729 1.1.1 original para o baseline e usa árvores geradas por `tools/prepare.py` para a instrumentação e o candidato. A variante escalar usa a árvore candidata com as flags SIMD desligadas. As variantes dinâmicas ativam pitch, correlações dos codebooks fixo e adaptativo e, conforme a engine, autocorrelação LPC single-channel ou multicanal. O decoder das engines segue o mesmo algoritmo. O profiling adiciona escopos ao código gerado e usa contadores por thread. A matriz de pesquisa também compila versões com as decisões de pitch e dos codebooks resolvidas no pré-processamento.

O runner distribui as chamadas circularmente entre workers e mantém contextos independentes de encoder e decoder. Os workers constroem seus contextos antes da liberação conjunta. Cada worker organiza canais por fase de chegada e divide cada grupo em lotes. Apenas as engines multicanal agrupam chamadas no mesmo lote. A ordem dos quadros de cada chamada é preservada. A afinidade v0.2 selecionava CPUs lógicas consecutivas. A v0.3 conserva essa opção e registra a CPU selecionada quando uma política de afinidade é solicitada.

O corpus tem 12 fluxos de 400 quadros, com offsets por chamada. O encoder recebe G.711, produzido a partir de sinais sintéticos, silêncio ou um WAV PCM16 mono de 8 kHz. O decoder recebe quadros G.729 pré-codificados; VAD permanece desligado nas medições de pipeline. A geração fica fora da medição. Os fluxos se repetem a cada quatro segundos e a geração sintética usa a biblioteca matemática do host. As comparações por plataforma devem usar o mesmo corpus e configuração. A equivalência entre plataformas exige arquivos de entrada comuns.

O servidor local consome JSON Lines do runner, persiste cada resultado e controla a execução sequencial dos presets. O frontend lê os mesmos resultados usados para CSV, JSON e XLSX. `tools/verify.py` compara o hash de todas as saídas dos testes nativos e usa a checagem byte a byte entre a configuração de teste e o controle interno da mesma build. O verificador de matriz acrescenta a comparação direta de traces completos contra o executável upstream.

## Janela e unidade

- Um quadro G.729 tem 80 amostras e 10 ms. Um pacote lógico por sentido contém `ptime / 10` quadros. O laboratório simula os eventos de chegada e prazo sem transmitir pacotes RTP.
- No tempo real, uma chegada agendada é elegível se estiver no intervalo semiaberto entre o início e o fim da janela nominal. Cada pacote tem prazo absoluto de chegada mais `ptime`. Uma conclusão depois do fim nominal pode atender ao seu prazo. O runner permite iniciar grupos até o fim nominal mais um `ptime` e conclui grupos já iniciados, mesmo se cruzarem esse limite. A contagem de drain identifica pacotes concluídos depois do fim nominal.
- No throughput, o critério é o início de um grupo antes do fim nominal. O controle puro admite blocos de 32 quadros. Um lote admitido termina inteiro. A janela de observação vai do início comum até o fim nominal ou até a última conclusão medida, o que ocorrer por último. A taxa de quadros e a ocupação de CPU usam essa janela. A CPU soma os tempos das threads e exclui corpus, inicialização e warm-up. A granularidade de contabilização por thread do Windows limita medições curtas.
- Cada sessão é avaliada nos sentidos solicitados. Um atraso é um pacote concluído depois do prazo. Uma falta é um pacote elegível sem conclusão. `missing_frames` converte essas faltas para quadros. O modo scheduler usa quadros simulados em campos próprios.
- Os percentis de latência usam o limite inferior da classe do histograma. A resolução é de 0,1 ms abaixo de 100 ms, 1 ms até 1 s e 10 ms até 60 s, com classe de overflow. O máximo observado usa a medição direta. Em throughput, a latência descreve o serviço de um lote em saturação.
- As métricas de fila e serviço usam início do lote e conclusão. O wake-up é medido por fase, portanto um lote anterior pode contribuir para o atraso de despertar observado; a comparação com o scheduler isolado ajuda a medir esse efeito.

## Controles

| Pipeline | Conteúdo |
|---|---|
| `codec` | Um contexto persistente por worker e sentido, com PCM pré-expandido e entrada G.729 preparada |
| `g711` | Mesmo controle com conversão G.711 na entrada ou na saída |
| `channel` | Contextos por chamada, seleção de canal e lote, PCM pré-expandido |
| `full` | Transcoding completo em memória |
| `scheduler` | Chegadas e prazos, com quantidade opcional de operações inteiras determinísticas por quadro |

`--telemetry 0` desabilita a publicação de progresso e os histogramas. A admissão e a contabilização de prazos continuam ativas. `--checksum 0` elimina o checksum de diagnóstico. Os contadores de progresso são publicados com menor frequência e isolados por alinhamento de 64 bytes. Profiling instrumentado inclui tempo de parede, invocações e tempo inclusivo e exclusivo. Esses dados servem ao diagnóstico do pipeline.

## Verificação do histórico

Os JSON da raiz de `results/` contêm 397 execuções v0.2 em 24 presets e 16 engines/builds, com 48.224 pacotes atrasados, zero pacotes faltantes e 10 aprovações em 48 execuções fixas de tempo real. A tabela apresenta as medianas recomputadas em µs de CPU por quadro.

| Controle | Baseline | Comparação |
|---|---:|---:|
| Encoder completo | 11,528 | LPC Fast 11,587 · Scalar 11,792 |
| Decoder | 2,563 | Combined 2,579 |
| Bidirecional | 7,016 | Combined 7,038 |
| Matriz GCC | 11,439 | Native 10,868 · Native+LTO 10,742 |

Nos 60 registros históricos de escalabilidade, a razão entre a duração medida registrada e a nominal variou de 0,999997 a 1,000013. Esse desvio de denominador é pequeno diante da queda de eficiência observada entre um e dois workers. O corpus e a semântica de métricas mudaram na v0.3. Use o histórico para reproduzir hipóteses.

## G.711

O teste automatizado percorre todos os 256 códigos de cada lei para expansão e os 65.536 valores PCM16 de cada lei para compressão. O oráculo usa limites de segmento e níveis de reconstrução independentes do cálculo de segmento do runner. A compressão μ-law do runner v0.2 usava magnitude por complemento de dois no ramo negativo. O G.191 usa complemento de um, o que altera 127 valores PCM16 nas fronteiras de quantização. A correção altera as saídas PCMU afetadas e preserva a conversão PCMA. [Recomendação G.191](https://www.itu.int/rec/T-REC-G.191/en) · [Código ANSI-C do módulo G.711](https://github.com/openitu/STL/tree/dev/src/g711) · [RTP e G.729 no RFC 3551](https://www.rfc-editor.org/rfc/rfc3551.html#section-4.5.6)

## Reprodução

```powershell
ctest --test-dir build/v03 --output-on-failure
python tests/bench_metrics.py build/v03/bin/lab-baseline.exe
python tools/measure_research.py integrity --build-dir build/v03 --environment windows-amd-5950x
```

O teste de métricas verifica contabilização para ptime de 10 a 40 ms, consistência entre duração, throughput e CPU por quadro e campos de diagnóstico desabilitados. A busca sustentável examina cargas progressivas mesmo após falhas, repete níveis inconsistentes e só confirma uma carga se três medições prolongadas atenderem aos prazos, à integridade e ao orçamento de CPU. O maior valor confirmado descreve as cargas amostradas. A capacidade computacional usa as execuções de throughput.

O launcher headless `python tools/measure_capacity.py --build-dir build --environment windows-amd-5950x` usa a mesma busca do servidor. Ele separa o resumo de throughput (`compute.json`) dos relatórios por estratégia de espera em `capacity/`. Na rodada Windows com Native+LTO, 850 chamadas ofertadas em throughput deram 718,86 chamadas equivalentes bidirecionais pela mediana de três repetições. A busca em tempo real foi interrompida durante as confirmações do timer nativo e não chegou ao ensaio híbrido. Os registros parciais estão em `results/windows-amd-5950x/capacity-20261203T103249Z-9725476b/`.
