# EXP-078 · Escalabilidade por CCD e SMT no Ryzen

Comparamos bcg729 e Indexed Target com Native+LTO no Ryzen 9 5950X Windows. O runner identificou os dois grupos L3 e os pares SMT pela topologia do Windows. Em 2, 4 e 8 workers, comparamos um CCD com distribuição entre os dois. Em 16 workers usamos apenas núcleos físicos. Em 24 acrescentamos oito irmãos SMT divididos pelos dois CCDs. Em 32 usamos todos os irmãos.

Quatro pares de 5 s por colocação, após 2 s de aquecimento. Cada worker teve 200 chamadas bidirecionais PCMA com o mesmo corpus inglês. A ordem de colocações e de braços foi invertida entre rodadas pares e ímpares. Todas as 80 observações passaram nas verificações de afinidade, quantidade de direções, relógio e fingerprint `28edc477244318f0`.

| Workers e colocação | Quadros/s bcg729 → Indexed Target | Speedup bcg729 → Indexed Target | Eficiência por núcleo físico | CPU pareada de Indexed Target |
|---|---:|---:|---:|---:|
| 1, CCD 0 | 153.253 → 155.458 | 1,00× → 1,00× | 100,0% → 100,0% | −0,90% |
| 2, CCD 0 | 304.816 → 311.382 | 1,99× → 2,00× | 99,5% → 100,2% | −1,36% |
| 2, distribuídos | 296.213 → 300.409 | 1,93× → 1,93× | 96,6% → 96,6% | −0,88% |
| 4, CCD 0 | 595.028 → 603.939 | 3,88× → 3,89× | 97,1% → 97,1% | −1,10% |
| 4, distribuídos | 583.807 → 597.748 | 3,81× → 3,85× | 95,2% → 96,1% | −2,15% |
| 8, CCD 0 | 1.160.618 → 1.176.689 | 7,57× → 7,57× | 94,7% → 94,6% | −1,64% |
| 8, distribuídos | 1.158.943 → 1.177.078 | 7,56× → 7,57× | 94,5% → 94,7% | −1,73% |
| 16, núcleos físicos | 2.195.842 → 2.221.534 | 14,33× → 14,29× | 89,6% → 89,3% | −1,03% |
| 24, SMT parcial | 2.382.019 → 2.414.238 | 15,54× → 15,53× | 97,1% → 97,1% | −1,00% |
| 32, SMT completo | 2.560.749 → 2.575.391 | 16,71× → 16,57× | 104,4% → 103,5% | −1,69% |

O ganho agregado de 16 para 32 workers foi de 16,62% no bcg729 e 15,93% em Indexed Target, pela razão entre medianas. A eficiência física em 24 e 32 usa os mesmos 16 núcleos no denominador. A eficiência lógica em 32 foi de 52,2% e 51,8%, respectivamente. A diferença de colocação foi maior em dois workers e quase desapareceu em oito. A amostra não separa frequência de efeitos do L3. Em todos os casos, a mediana do p99 de serviço caiu no primeiro intervalo do histograma, inferior a 0,1 ms.

**Decisão** — A triagem sustenta testar primeiro núcleos físicos e usar SMT como expansão de throughput sob carga, com prazos confirmados em execução própria. O ensaio não inclui capacidade em tempo real, afinidade automática ou processos independentes. [Manifesto, contagens e registros por observação](evidence/exp-078-ryzen-multicore.zip)
