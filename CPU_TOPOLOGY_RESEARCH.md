# Topologia de CPU e afinidade dos workers

O runner descobre a topologia antes de iniciar os workers. `lab-baseline --info` exporta os processadores disponíveis, seus núcleos, pacotes, nós NUMA e grupos, os conjuntos de processadores que compartilham cada cache e as extensões relevantes à pesquisa. O campo `core` informa se dois IDs pertencem ao mesmo núcleo dentro do manifesto. O CPUID fornece fabricante, modelo, família e stepping. A identificação de microarquitetura cobre as famílias relevantes aos experimentos; o campo fica vazio para assinaturas sem mapeamento. Para reportar AVX, AVX2 e AVX-512, a descoberta verifica também os estados vetoriais que o sistema operacional habilitou em XCR0.

## Políticas

| Valor de `--affinity` | Ordem de seleção |
|---|---|
| `none` ou `0` | O sistema operacional distribui os workers. |
| `logical` ou `1` | IDs lógicos na ordem do grupo e do número. Conserva a seleção por índice dos experimentos anteriores. |
| `physical` | Primeiro seleciona um processador lógico de cada núcleo elegível. Depois, seleciona os demais irmãos SMT. |
| `smt` | Seleciona irmãos elegíveis no mesmo núcleo antes de passar ao seguinte. Exige ao menos um par elegível. |
| `p-cores` e `e-cores` | Prioriza núcleos distintos dentro da classe de desempenho ou eficiência reportada. Exige uma classe identificada. |
| `numa` | Prioriza núcleos distintos no nó indicado por `--numa`. Sem o argumento, usa o nó do processador ocupado pelo runner durante a descoberta. A alocação de memória segue a política vigente do sistema. |
| `manual` | Respeita a ordem dos IDs em `--cpus`. O Windows usa `grupo:número` e aceita um número isolado como grupo zero. O Linux usa IDs numéricos. |

Agrupar dois workers no mesmo nó NUMA permite que eles compartilhem cache ou usem caches distintos conforme a topologia da CPU. Para repetir um cenário, registre os IDs efetivamente fixados e seus grupos de cache, além do nome da política.

## Descoberta por sistema operacional

- Windows usa `GetLogicalProcessorInformationEx` para núcleos, pacotes e caches, `GetNumaProcessorNodeEx` para nós e `SetThreadGroupAffinity` para fixação. A lista considera grupos e máscaras do processo e informações sobre reservas de CPU disponíveis em `GetSystemCpuSetInformation`. As classes de eficiência mais baixa e mais alta identificam as duas classes de interesse em máquinas heterogêneas. A API de fixação determina se o sistema aceita cada ID no momento do teste. [Topologia lógica do Windows](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getlogicalprocessorinformationex), [grupos do Windows](https://learn.microsoft.com/en-us/windows/win32/procthread/processor-groups), [classes de eficiência](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-processor_relationship), [CPU Sets](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemcpusetinformation).
- Linux cruza a máscara retornada por `sched_getaffinity` com os IDs de pacote, listas de irmãos SMT, caches e nós exportados por sysfs. `sched_setaffinity` fixa o worker atual. Em Intel híbrido, uma thread temporária verifica o tipo de núcleo pelo CPUID no processador de destino. [Topologia do kernel Linux](https://www.kernel.org/doc/html/v6.7/admin-guide/cputopology.html), [afinidade no Linux](https://www.kernel.org/pub/linux/docs/man-pages/book/man-pages-6.10.pdf), [CPUID em processadores Intel híbridos](https://www.intel.com/content/www/us/en/developer/articles/guide/12th-gen-intel-core-processor-gamedev-guide.html).

Os contadores de núcleos, nós e grupos se referem à topologia visível ao processo. Um manifesto de VM retrata a topologia apresentada ao guest. O mapeamento CPUID para Cascade Lake usa família 6, modelo 0x55 e stepping 6 ou 7. [Assinaturas CPUID da Intel](https://www.intel.com/content/dam/develop/public/us/en/include/software-security/affected-processors-2025tab-february2025.html).

## Verificação local

O teste `cpu_topology` verifica a ordenação em uma topologia sintética com dois nós NUMA e classes heterogêneas, a validação de CPU manual e a recusa de um cenário SMT sem irmãos elegíveis. Em Windows e Linux, também verifica que uma thread executa no processador lógico selecionado após a fixação.

A execução em Windows com GCC confirmou 16 núcleos físicos, 32 processadores lógicos, um grupo e um nó NUMA no AMD Ryzen 9 5950X. A dupla `0:0,0:1` compartilha um núcleo. A dupla `0:0,0:2` usa núcleos distintos dentro do mesmo domínio de L3. A dupla `0:0,0:16` usa domínios de L3 distintos. Cada núcleo expõe 32 KiB de L1 de dados, 32 KiB de L1 de instruções e 512 KiB de L2. Os dois domínios de L3 expõem 32 MiB cada. [AMD Ryzen 9 5950X](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-9-5950x.html).

O cenário Windows validado tem um único grupo de processadores e um único nó NUMA. A classificação de classes de núcleo e os nós múltiplos foram cobertos pela topologia sintética. A fixação nativa em Linux e os grupos múltiplos do Windows exigem verificação nos ambientes correspondentes.

## Comparação entre um e dois workers

Compare um worker fixado em cada ID de interesse, dois workers SMT, dois núcleos distintos com L3 compartilhado, dois núcleos em domínios de L3 distintos e dois workers sem fixação. Faça séries com chamadas totais constantes e com chamadas por worker constantes, preservando engine, compilador, direção, corpus e janela de medição. Para dois processos independentes, fixe cada processo em um dos IDs usados no teste de dois workers, sincronize suas janelas e compare o throughput agregado nas janelas sobrepostas.

Uma diferença entre os pares demonstra um efeito da configuração nesse cenário. Para atribuí-la a recursos específicos, compare CPU por frame, throughput, mudanças de contexto e migrações. Frequência efetiva e eventos de cache dependem dos contadores disponíveis. O modelo histórico comparava afinidade lógica por índice, uma política que seleciona o mesmo núcleo para os primeiros dois workers desta máquina. A topologia torna esse emparelhamento verificável e permite medir a sua contribuição sob as mesmas condições.
