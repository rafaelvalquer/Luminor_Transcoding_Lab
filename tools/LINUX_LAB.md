# Execução headless em Debian 13

O runner usa o mesmo `tools/prepare.py`, CMake/Ninja e validação do laboratório Windows. O driver local cria um diretório novo para cada execução e registra o commit Git, o estado do checkout e o SHA-256 da cópia de fontes e da dependência bcg729. A cópia inclui as alterações locais nos arquivos de build e código do laboratório, o ZIP fixado do bcg729 e o WAV explicitamente selecionado. Builds locais existentes ficam fora da cópia.

## Docker Desktop

```powershell
python tools/platform_lab.py docker --smoke
python tools/platform_lab.py docker --compiler clang --config Debug --smoke
python tools/platform_lab.py docker --config Debug --sanitizers
```

O primeiro comando usa a imagem `luminor-transcoding-lab:debian13`, criada a partir de `docker/Dockerfile` quando necessário. Use `--rebuild-image` para forçar a atualização e `--base-image debian:13-slim@sha256:<digest>` para fixar a imagem base. A execução do contêiner ocorre sem rede. São arquivados o ID da imagem, as versões das ferramentas, a configuração do CMake, a linha de compilação de cada unidade e os hashes dos executáveis.

Para o ensaio de equivalência dos vetores oficiais Annex A no Docker, salve o ZIP da edição 06/2012 em `build/itu-g729-2012.zip` e execute `python tools/platform_lab.py docker --itu-archive build/itu-g729-2012.zip --compiler clang --sanitizers`. A coleta grava `output/itu-annex-a.json`. [EXP-048](../experiments/EXP-048.md)

O ensaio de processos sincronizados roda com `python tools/platform_lab.py docker --process-topology --topology-repeats 3`. Ele usa os pares SMT e L3 expostos ao contêiner e salva os dados em `output/process-topology-*/`. [EXP-049](../experiments/EXP-049.md)

O ensaio de temporização sem codec roda com `python tools/platform_lab.py docker --scheduler --scheduler-repeats 3`. Ele compara cinco modos de espera com afinidade física e salva os dados em `output/docker-linux-amd-5950x/scheduler-*/`. No Windows, execute `python tools/measure_research.py scheduler --build-dir build --environment windows-amd-5950x --repeat 3` com `lab-baseline` compilado nesse diretório.

`python tools/platform_lab.py docker --soa --soa-repeats 3` valida o trace e compara MC4, MC8 e MC16 com o controle que reconstrói a janela a cada quadro e com o bcg729 LTO portátil. Os resultados estão em `output/docker-linux-amd-5950x/soa-*/`.

## AWS Intel Xeon

```powershell
python tools/platform_lab.py aws --discover
python tools/platform_lab.py aws --provision --smoke
```

A descoberta consulta o host pelo alias SSH `luminor-sbc-lab` e salva o inventário localmente. Essa fase só lê as informações do host. A segunda operação transfere o snapshot de fontes para um diretório novo sob `~/luminor-transcoding-lab/runs`, compila, valida e coleta resultados. A conexão exige a chave de host já conhecida pelo OpenSSH. Se a sincronização exigir aprovação na sessão Codex, solicite aprovação para esse envio com o escopo do snapshot.

`--provision` baixa pacotes Debian para o diretório da execução e extrai G++, CMake e Ninja em uma toolchain privada. A versão de G++ acompanha o GCC instalado no host. Os pacotes e respectivos hashes ficam registrados. A compilação usa um job por padrão. A validação e o teste de uma chamada ocorrem em um escopo transitório com quota de 25% de uma CPU e prioridade reduzida. Os serviços de gestão do SBC e PostgreSQL estavam ativos na descoberta inicial. O teste verifica o funcionamento sob essa quota. A homologação de throughput e SMT exige uma janela de carga adequada.

A descoberta confirmou Debian 13.8, kernel `6.12.116+deb13-cloud-amd64`, KVM, Xeon Platinum 8259CL, duas CPUs lógicas no mesmo núcleo apresentado pela VM, 939 MiB de RAM e ausência de swap. O Linux expôs AVX2 e as extensões AVX-512 F, DQ, CD, BW e VL. O GCC 14.2 selecionou `skylake-avx512` com `-march=native` e indicou VNNI desativado. Com a autorização de transferência, a toolchain privada passou pelo build, os seis testes nativos, os dez testes Python, a validação diferencial e o smoke de uma chamada. O wrapper do G++ usa o plugin e os executáveis LTO da mesma versão do GCC do sistema.

Os modos `--plan` e `--matrix` da AWS usam o mesmo limite transitório e um job de compilação. Os dados limitados servem à triagem. Durante uma janela autorizada, `--aws-full-cpu` remove a quota do laboratório e mantém a prioridade reduzida e um job. `--matrix-benchmark 10` mede as builds validadas com dez repetições de CPU por quadro e throughput. Os perfis GCC são arquivados em `output/matrix/profiles.tar.gz` para preservar seus nomes durante a coleta para Windows.

Em uma matriz com `--matrix-benchmark`, passe `--dataset caminho-da-voz.wav` para avaliar o WAV nos pares e `--matrix-direction encode --matrix-direction both` para registrar as duas cargas separadamente. A seleção de entradas distribui os 12 fluxos pelo WAV e registra o hash tanto do arquivo quanto do corpus utilizado. `tools/prepare_voice_corpus.py` reúne clipes licenciados, alinha as junções a quadros de 10 ms e salva um manifesto dos recortes. [EXP-060](../experiments/EXP-060.md)

## Seleção de configurações e testes

O conjunto padrão compila os binários necessários para CTest e `tools/verify.py`. Acrescente outros alvos à lista em `--targets` para executar a matriz opt-in. Use `--skip-validation` quando a triagem exigir um subconjunto dos alvos. As opções do CMake podem ser passadas com `--cmake-arg=-DCHAVE=VALOR`. Cada execução trabalha em um diretório novo. O treinamento e consumo de um perfil PGO devem ocorrer no mesmo diretório de build antes de um benchmark final, seguindo a matriz do laboratório.

O modo `--matrix` executa a matriz do compilador com a comparação byte a byte, incluindo as duas fases de PGO no mesmo build. Os perfis e logs são coletados em `output/matrix/`. Use `--training-dataset` para fornecer um WAV licenciado de treino distinto do corpus de avaliação.

```powershell
python tools/platform_lab.py docker --matrix --family baseline --family combined-static --variant pgo --variant pgo-lto
```

Para comparar configurações no Docker, crie um JSON com uma entrada por ensaio. A ordem da lista é a ordem de execução.

```json
[
  {
    "label": "baseline-1",
    "target": "lab-baseline",
    "repeat": 1,
    "args": ["--mode", "throughput", "--calls", "16", "--seconds", "2", "--warmup", "1"]
  },
  {
    "label": "combined-static-1",
    "target": "lab-combined-static-o3",
    "repeat": 1,
    "args": ["--backend", "avx2-combined", "--mode", "throughput", "--calls", "16", "--seconds", "2", "--warmup", "1"]
  }
]
```

```powershell
python tools/platform_lab.py docker --plan caminho-do-plano.json --targets lab-baseline lab-candidate lab-profile lab-candidate-profile simd-test cpu-topology-test lab-combined-static-o3
```

Para incluir voz licenciada, use `--dataset caminho-da-voz.wav` no driver local e `["--audio", "wav", "--wav", "datasets/input.wav"]` nos argumentos do ensaio. O arquivo precisa ser PCM16 mono a 8 kHz. O SHA-256 do WAV é registrado.

`--perf` repete cada ensaio com `perf stat` e registra as métricas e diagnósticos separadamente. O acesso a contadores depende do kernel e da virtualização. O runner registra a falha do profiler sem comprometer a coleta primária.

### Ocupação do decoder em tempo real

Nos alvos com decoder em lote, `decoder_batch_hist` conta lotes concluídos por número de canais. Cada quadro de 10 ms conta como uma execução do lote. Em tempo real, `decoder_planned_batch_hist` conta os lotes previstos pelas fases de chegada, incluindo o trabalho que pode faltar ao fim da janela. Em throughput, esse campo é `null`.

`decoder_simd_batches` conta os lotes de oito lanes executados com AVX2 disponível. `decoder_scalar_batches` inclui lotes parciais e execuções de builds ou CPUs sem o kernel AVX2. `timer_fallbacks` continua medindo somente o temporizador. Para observar ocupação com pacing, combine `--mode realtime` e `--traffic staggered` e controle `--batch`, `--calls` e `--ptime`. As fases escalonadas são fixas, com intervalos de 1 ms.

No runner, `--occupancy-traffic aligned` concentra todos os pacotes da rodada na mesma fase e serve de controle para o tráfego escalonado. Use o mesmo arquivo G.729 e os mesmos casos ao comparar as distribuições.

A grade pareada usa as mesmas chegadas para B1, C2 (`decoder-batch-avx2-pairs`), C6 (`postfilter-residual-avx2-pairs`) e o decoder persistente. Após compilar e validar esses alvos e `lab-baseline`, forneça o corpus G.729 congelado e escolha a variante de compilação correspondente ao controle da arquitetura.

```powershell
python tools/measure_research.py decoder-occupancy --build-dir build/compiler-matrix/build --environment aws-intel-8259cl --decode-input datasets/decode.g729 --occupancy-variant lto --occupancy-calls 200 --repeat 10 --seconds 3
```

O perfil usa um worker físico e cruza ptime 10, 20 e 30 ms com limites de lote 1, 2, 4 e 8. Cada rodada mantém os braços do mesmo cenário adjacentes e a ordem é invertida na rodada seguinte. No Ryzen, selecione `--occupancy-variant native-lto` e o ambiente correspondente. O padrão mede apenas decode e `--direction both` acrescenta encode. Use `--case b1-20ms-mc8 --case c2-20ms-mc8 --case c6-20ms-mc8 --case persistent-20ms-mc8` para isolar um cenário. Os JSON individuais incluem histogramas planejado e realizado. O CSV e o resumo incluem dispersão, latências, proporção SIMD, atrasos, faltas e fallback do timer. A grade mede ocupação e prazos nas cargas propostas.

## Resultados

Os resultados são gravados em `results/docker-linux-amd-5950x/run-*/` ou `results/aws-intel-8259cl/run-*/`. Os subdiretórios de saída contêm manifestos, configuração, logs e resultados brutos. Quando houver um plano Docker, os resultados do runner também são gravados no formato de histórico do frontend, acompanhados de um CSV com os campos escalares. Ensaios de fumaça ficam disponíveis como diagnóstico bruto.

Em 2 de dezembro de 2026, o Docker com GCC 14.2 compilou os seis alvos de validação, passou nos cinco testes CTest, nos nove testes Python e na validação dos 12 backends do verificador. O ensaio de uma chamada bidirecional, um worker e um segundo processou 100 pacotes e 200 quadros, com zero perdas e zero atrasos. Esse resultado documenta o funcionamento do fluxo local. Os arquivos estão em `results/docker-linux-amd-5950x/run-20261203T024439Z-72ea42c3/output/`.

No mesmo ambiente, Clang 19 validou byte a byte o baseline O3 e o Combined Static O3 em 21.504 quadros por configuração, incluindo saídas de zero bytes, quadros SID e quadros de voz. O manifesto está em `results/docker-linux-amd-5950x/run-20261203T024601Z-573befff/output/matrix/manifest.json`. Um ensaio instrumentado separado confirmou a leitura pelo histórico do laboratório, com tempos exclusivos, tempos inclusivos e contagens por função no registro `results/docker-linux-amd-5950x/run-20261203T024637Z-1b0c31c6/output/frontend-profile-smoke.record.json`.

Em um checkout Linux isolado, execute `python3 tools/linux_lab.py /caminho/novo/do/resultado --smoke`. O diretório `build/` do checkout pode ser alterado por essa execução. Caso um build já tenha usado outro compilador ou opções incompatíveis, use um checkout isolado por configuração.
