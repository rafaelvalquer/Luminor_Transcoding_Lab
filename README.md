# Luminor Transcoding Lab

Laboratório local de pesquisa G.711 ↔ G.729 para Windows x64, com frontend no navegador, backend Python (biblioteca padrão) e motor C/C++ nativo. Sem Docker, WSL, Visual Studio Build Tools, Node.js ou serviços externos em execução. Usa GCC/WinLibs, CMake e Ninja. O ZIP contém fontes e scripts, não executáveis Windows pré-compilados.

## Pesquisa v0.6.1

A recuperação da integração mantém o laboratório na versão 0.4.0 e as métricas no esquema 3. A pesquisa v0.6.1 valida os candidatos de encoder e decoder em Linux GCC, Linux Clang e Windows MinGW. O estado de cada engine, os controles por arquitetura e os critérios de promoção estão nos [resultados v0.6](V06_RESULTS.md), na [recuperação da integração](V061_INTEGRATION_RECOVERY.md) e no [registro de experimentos](research/EXPERIMENT_REGISTRY.md).

A bateria **Contrastes exatos v0.6.1** oferece triagens de C7 no Xeon, C4 no Ryzen e síntese de curto prazo no pós-filtro. Cada contraste exige os dois executáveis conferidos pelo manifesto da matriz de compilação. O painel usa o corpus configurado no preset. As campanhas com voz congelada e os ensaios de prazos têm comandos e parâmetros nos relatórios [EXP-083](experiments/EXP-083-combined-exact-engine.md) e [EXP-091](experiments/EXP-091-batched-postfilter-synthesis.md).

## Pesquisa v0.4

A v0.4 mantém bcg729 com GCC LTO portátil como B1 e reúne os experimentos de Phi esparsa, compacta e indexada, seleção de pares AVX2 e correlação alvo–impulso entre atrasos. A geração dos candidatos experimentais é opcional na matriz de pesquisa. O [relatório v0.4](V04_RESULTS.md) reúne os resultados no Xeon e no Ryzen, os testes de integridade e o estado da campanha em tempo real.

## Pesquisa v0.3

A branch de pesquisa inclui revisão das métricas, controles de codec e scheduler, afinidade por topologia física, matriz de builds e execução headless. O frontend continua executando localmente e pode usar outro diretório de build com `LUMINOR_BUILD_DIR`.

- [Auditoria das medições](BENCHMARK_INTEGRITY_AUDIT.md)
- [Estado da pesquisa e resultados](RESEARCH_MASTER_PLAN.md)
- [Topologia e políticas de afinidade](CPU_TOPOLOGY_RESEARCH.md)
- [Revisão científica do G.729](SCIENTIFIC_LITERATURE_REVIEW.md)
- [Execução Linux, Docker e AWS](tools/LINUX_LAB.md)

Para manter a build histórica durante a pesquisa no Windows:

```powershell
python tools/prepare.py
cmake -S . -B build/v03 -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/v03 --parallel 4
ctest --test-dir build/v03 --output-on-failure
python tools/verify.py --build-dir build/v03
$env:LUMINOR_BUILD_DIR = 'build/v03'
$env:LUMINOR_ENVIRONMENT = 'windows-amd-5950x'
python server.py
```

Use `LUMINOR_ENVIRONMENT` somente com o rótulo que corresponder à máquina utilizada. O comparador mantém o ambiente e a versão das métricas vinculados às execuções.

## Atualizar da v0.1 (recomendado)

1. Feche o laboratório anterior (Ctrl+C no terminal).
2. Extraia este ZIP em uma **nova pasta**. Ex.: `C:\Projetos\Luminor_Transcoding_Lab_v02`.
3. Execute `migrar_v01.bat`, informe a pasta antiga, por exemplo `C:\Projetos\Luminor_Transcoding_Lab`. O migrador copia o código-fonte original bcg729 e o archive, quando presentes, além dos JSONs de resultados e WAVs. Não copia `build` nem o candidato anterior, não altera a versão antiga e não sobrescreve resultados existentes. Se a fonte original está disponível, não é preciso baixá-la novamente.
4. No VS Code, abra a nova pasta e, no PowerShell integrado, execute:

```powershell
$env:LUMINOR_MINGW_BIN = 'C:\tools\mingw64\bin'
$env:Path = "$env:LUMINOR_MINGW_BIN;$env:Path"
cmd /c start.bat
```

5. O setup compila as engines, testa os kernels e verifica cada backend com comparação diferencial de bitstream/PCM. Backends que falharem ficam indisponíveis; o baseline só será habilitado após seu teste. O navegador abre `http://127.0.0.1:8765` ou a próxima porta livre indicada no terminal. Mantenha a janela aberta.

Os dois problemas relatados na v0.1 (loop CMake/Ninja com GLOB e linkedição C/C++) foram corrigidos: lista explícita de arquivos `.c` e `extern "C"` nos cabeçalhos bcg729. A compilação usa GCC portátil já instalado, detectado via PATH, `LUMINOR_MINGW_BIN`, `C:\tools\mingw64\bin` ou MSYS2 UCRT64. CMake e Ninja podem estar em diretórios diferentes. O build padrão usa até quatro jobs; opcionalmente defina `LUMINOR_BUILD_JOBS`.

### Instalação limpa

Python 3.10+ x64, GCC/G++ x64 (WinLibs UCRT/POSIX), CMake 3.20+, Ninja. Execute `start.bat`. Se não houver fonte anterior, `tools/prepare.py` baixa bcg729 1.1.1, commit `faaa895862165acde6df8add722ba4f85a25007d`, e gera as árvores candidatas e instrumentadas. Se a rede bloquear downloads, reutilize `vendor/bcg729-baseline` da v0.1 ou coloque o archive oficial em `vendor/bcg729.zip`. URL: https://codeload.github.com/BelledonneCommunications/bcg729/zip/faaa895862165acde6df8add722ba4f85a25007d . Não desative TLS. O laboratório não modifica o repositório Luminor SBC nem instala serviços de produção.

### Se houver erro de compilação

Leia a mensagem acima de `Falha na preparacao`. Preserve `vendor/`, `results/` e `datasets/`. No terminal da pasta nova, execute `Remove-Item -Recurse -Force .\build` somente se o cache estiver inconsistente; depois `cmd /c start.bat`. Para recompilar após alterações no código, use `cmd /c setup.bat` e reinicie o servidor. Se um backend específico falhar na validação, veja `build/validation.json` (o erro é registrado por engine). Não desative a validação para forçar os modos AVX2.

## Executar a bateria automaticamente

O painel abre na seção **Bateria de experimentos**. A v0.3 acrescenta baterias de integridade e topologia às quatro baterias originais:

| Bateria | Conteúdo |
|---|---|
| Triagem rápida (padrão) | Encoder em throughput: novos hotspots, combinado/híbrido e controle escalar; profiling de encoder separado. |
| Pesquisa completa | Encoder completo, MC4/MC8/MC16, decoder, bidirecional, 100/200 chamadas em tempo real, rajadas, profiling encoder/bidirecional, compiladores, PCMU e silêncio. |
| Escalabilidade multicore | 1, 2, 4, 8 e 16 workers (limitado aos processadores lógicos disponíveis), 200 chamadas configuradas por worker, throughput bidirecional. |
| Capacidade sustentável | Busca de capacidade com 1, 2, 4 e 8 workers, conforme CPU disponível, sem profiling. |

Escolha uma bateria, marque/desmarque os presets ou pressione **Todos**. Cada cartão mostra parâmetros e permite carregar a configuração no formulário manual pelo botão **Editar** (a edição manual não altera o preset salvo). Duração, warm-up, repetições e seed podem ser sobrescritos em todos os presets selecionados. Campos vazios mantêm as configurações originais. O botão **Executar presets selecionados** roda tudo sequencialmente, opcionalmente precedido pelo microbenchmark de LPC. A estimativa exibida é apenas a soma das janelas de medição e warm-up; não inclui corpus, verificação, processamento da interface ou os passos adicionais da busca de capacidade. A fila registra resultados parciais imediatamente e continua após falha de um preset. **Cancelar bateria** encerra o processo ativo e os presets pendentes.

A triagem rápida usa 200 chamadas, um worker, PCMA, ptime 20 ms, chegada sincronizada, 10 s de medição, 2 s de warm-up e duas repetições; profiling separado com 10 s e uma repetição. Execute primeiro essa bateria com todos os programas concorrentes minimizados/fechados quando possível e mantenha o computador ligado à energia. Em seguida, execute Pesquisa completa. Para confirmar resultados promissores, sobrescreva a duração para 60 ou 120 s, warm-up 15 s e repetições 5. Cada repetição alterna a ordem das engines dentro do cenário para reduzir viés térmico, sem eliminar totalmente esse viés. A escolha de workers refere-se a CPUs lógicas, não necessariamente núcleos físicos.

## Engines e linhas de pesquisa

| Backend | O que realmente mudou |
|---|---|
| `baseline` | bcg729 upstream intacto, Release (GCC padrão O3). |
| `scalar` | Árvore experimental com flags desativadas, mede overhead estrutural. |
| `avx2-single`, `avx2-multi` | Kernels LPC originais da v0.1 (runner revisado na v0.2). |
| `avx2-lpc-fast` | LPC single-channel com produtos em pares, acumulador 64-bit e correção de overflow excepcional; calcula 11 lags em voz sem VAD. |
| `avx2-multi-fast` | LPC multicanal SoA de 16 bits, vetorização de pares, fallback single para subgrupos menores que quatro. |
| `avx2-pitch` | Produto escalar de amostras alternadas no Open-loop Pitch Search (`getCorrelation`). Mantém seleção e ordem de busca. |
| `avx2-fixed` | Produtos escalares na correlação do alvo com resposta ao impulso do Fixed Codebook Search. **Não** vetoriza toda a busca nem a matriz Phi. |
| `avx2-adaptive` | Produto escalar Q12 na busca inteira inicial do Adaptive Codebook. **Não** altera busca fracionária nem todos os filtros. |
| `avx2-combined` | Pitch + Fixed Corr + Adaptive Corr, sem LPC experimental. |
| `avx2-combined-multi` | Três hotspots + LPC multicanal novo. |
| `avx2-auto` | Três hotspots + seleção híbrida por lote: single fast abaixo de 8 canais, MC original a partir de 8. Hipótese a medir, não auto-calibração ou espera dinâmica. |
| `baseline-o2`, `baseline-native`, `baseline-novec`, `baseline-lto` | GCC O2, O3 `-march=native` (codec), O3 sem vetorização automática e native + LTO (se suportado). |
| `baseline-pgo` | Opcional, após treinamento local com `pgo.bat` (GCC). |

Nenhum backend novo é disponibilizado sem a validação diferencial local. A lista pode variar com AVX2, LTO, PGO e resultados dos testes. O controle escalar inclui o overhead da árvore experimental. Compare os resultados da v0.1 e v0.2 por versão: o runner e o scheduler foram alterados, de modo que números históricos não são um benchmark A/B estritamente idêntico.

### Profiling interno

Use o preset Profiling interno ou o checkbox manual. Os executáveis instrumentados são separados; os benchmarks normais não incluem timers dentro do codec. O painel mostra tempo de parede exclusivo acumulado, contagem e nanossegundos por invocação de etapas (encoder/decoder restante, LPC, Levinson, pitch, correlações, adaptive/fixed codebook, matriz Phi e diagonais, síntese, quantização, filtros, G.711, preparação, transposição, espera e agendamento). Os tempos exclusivos descontam filhos instrumentados. O custo dos relógios e a preempção podem afetar a distribuição, especialmente funções muito pequenas e frequentes. Não interprete esses valores como tempo de CPU exclusivo de hardware; confirme hotspots com Windows Performance Recorder/Analyzer. Profiling não participa do ranking de performance nem da aprovação de capacidade.

### Diagnóstico de latência e resultados

- P99 de ponta a ponta lógico: instante programado até conclusão do lote. Fila P99: instante programado até início do lote. Serviço P99: início até fim do lote. Timer P99: atraso ao despertar em relação ao instante programado. Percentis são aproximados e independentes (não devem ser somados). Resolução de 0,1 ms até 100 ms, 1 ms até 1 s, 10 ms até 60 s; overflow explícito a partir de 60 s e máximo exato registrado. Em throughput não há espera programada e P99 representa duração do lote, não latência de chamada.
- Workers compartilham uma referência de início, usam timer de alta resolução do Windows quando disponível, publicam telemetria por fase em vez de por frame e contabilizam slots da janela programada. Há drenagem limitada de até um ptime para o último trabalho elegível. CPU e frames são normalizados pela duração nominal; o relatório guarda também o tempo efetivo medido, que pode incluir essa drenagem.
- Histograma de lotes registra a quantidade de grupos por tamanho; não é medição direta de uso de registradores. A chegada escalonada usa fases de 1 ms. Não existe micro-batching com espera dinâmica de microssegundos nesta versão.
- MHz antes/depois são snapshots reportados pelo SO (Windows `CallNtPowerInformation`, Linux cpufreq se disponível), não frequência efetiva de hardware nem monitoramento contínuo. Ausência de dado é exibida como indisponível.
- A comparação por preset usa medianas e faixa das repetições, sem misturar cargas ou modos. Ganhos positivos representam economia de CPU. A maior carga observada aprovada não equivale a garantia de SLA; confirme em várias repetições. O modo capacidade exige zero atrasos e faltas, CPU média e por worker ≤85% e afinidade bem-sucedida se solicitada.
- CPU µs/frame = tempo de CPU agregado de workers / frames processados. Em bidirecional, conta encodes + decodes; não compare esse valor diretamente com encode isolado. `equivalent_calls` de throughput não é capacidade sustentável. O checksum de execução é diagnóstico, não certificação de qualidade.
- Exporte **Excel** (XLSX com números reais, abas Resultados e Profiling), **CSV BR** (ponto e vírgula, vírgula decimal), **CSV RAW** (vírgula, ponto decimal) e **JSON** (melhor formato para análise completa). O CSV/XLSX antigo importado preserva versão `0.1`; novos campos ausentes ficam em branco. O microbenchmark automático é salvo separadamente em `results/micro/`. O botão Carregar histórico no comparador permite inspecionar resultados já gravados.

### PGO opcional

Feche o servidor antes de rodar `pgo.bat`. Ele gera um build dedicado, treina com corpus PCMA/PCMU, recompila usando os perfis e valida o binário antes de sua inclusão na bateria de compiladores. O script depende do suporte GCC a PGO; se falhar, a build principal permanece independente. Não é necessário para executar os demais presets. O PGO não foi validado ponta a ponta no ambiente Windows desta entrega.

## Escopo da referência e conformidade

O Luminor SBC usa RTPengine 12.5.1.31 e possui teste `lab/sipp/make-g729-tone.c` com bcg729. O laboratório usa a mesma família de codec (bcg729 1.1.1), não o daemon Linux completo, não confirma a identidade binária com o pacote Debian e não mede SIP, UDP, SRTP, DTMF, PLC, VAD/DTX nem integração de produção. Transcoding real em memória PCMA/PCMU ↔ G.729 Annex A, frames de 80 amostras / 10 ms / 10 bytes, ptime 10/20/30/40 ms. Usa 12 streams de 400 frames com offsets e corpus cíclico. Coloque WAV autorizado PCM16 mono 8 kHz em `datasets/` para testar áudio real manualmente. Nenhuma gravação pessoal é incluída.

A validação de cada backend usa comparações byte a byte de bitstream e PCM, 140 frames por canal em cinco tamanhos de lote (1, 4, 8, 13, 16), silêncio e extremos; hashes comparados ao baseline original. Kernels têm testes adicionais de extremos, autocorrelação 64-bit, dot modular 32-bit, pitch e Q12. Isso não substitui vetores oficiais ITU-T, testes PLC/DTX e interoperabilidade independente. Não se deve implantar em produção com base apenas neste laboratório. O SIMD multicanal permanece restrito ao LPC, não ao codec inteiro.

## CLI e estrutura

```powershell
.\build\bin\lab-baseline.exe --backend baseline --calls 200 --workers 1 --mode throughput --seconds 30 --warmup 5 --direction encode
.\build\bin\lab-candidate.exe --backend avx2-pitch --calls 200 --workers 1 --mode throughput --seconds 30 --warmup 5 --direction encode
.\build\bin\lab-candidate.exe --backend avx2-combined-multi --calls 200 --workers 1 --mode throughput --seconds 30 --warmup 5 --direction both --batch 8
.\build\bin\lab-profile.exe --backend baseline --calls 200 --workers 1 --mode throughput --seconds 10 --warmup 2 --direction encode
.\build\bin\simd-micro.exe
python tools\verify.py
python -m unittest discover -s tests -v
```

- `native/bench.cpp`: executor e simulador em memória; `native/simd.c`: kernels; `native/runtime.c`: flags por thread e profiling.
- `tools/prepare.py`: patch reproduzível e estrito em upstream fixado; `tools/verify.py`: validação por backend.
- `presets.py`: catálogo versionado de 24 presets e baterias; `server.py`: fila local; `export_results.py`: CSV/XLSX sem dependências externas.
- `web/`: interface local; `results/`: JSONs persistentes; `datasets/`: WAVs locais; `experiments/`: notas de pesquisa.

## Licenças, segurança e testes

bcg729 é GPLv3 ou licença comercial conforme upstream. O download inclui licença e código-fonte. Avalie obrigações de licenciamento antes de redistribuir binários ou integrar a produto fechado. API vinculada apenas a `127.0.0.1`; não exponha por proxy ou redirecionamento de portas. Não desative certificados TLS. Nenhuma alteração no repositório original foi feita.

Testes locais de kernels AVX2, backend, fila e exportações aprovados, incluindo leitura do XLSX por biblioteca independente e teste de contagem do scheduler com stub temporário **não incluído no ZIP**. O ambiente desta entrega é Linux e não consegue baixar o archive completo bcg729. Portanto, não foi possível compilar/testar o codec completo nem executar a aplicação em Windows. O setup fará essa verificação local, reaproveitando a fonte que já funcionou na v0.1. Consulte `TEST_REPORT.md`. Os números de microbenchmark não representam ganho medido de transcoding completo.
