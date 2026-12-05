# EXP-092 · Limiar para descartar passagens de Pulse Pairs

O limite identificou poucas passagens descartáveis em voz real. A triagem mediu a incidência no Ryzen Windows com MinGW GCC 16.2 e Native+LTO. O encoder executou todas as passagens de Fused e conferiu cada descarte previsto contra o vencedor observado.

## Limite e desempate

Após a primeira passagem do subquadro, o incumbente global tem quadrado de correlação `Sg ≥ 0` e energia `Eg > 0` quando o certificado do EXP-082 vale. A primeira etapa da passagem corrente escolhe dois pulsos em pistas distintas. Seja `P` a soma das correlações desses pulsos. Sejam `Mr` e `Mc` os maiores valores das outras duas pistas. Com as correlações normalizadas em `[0, 8192]`, a soma das quatro está em `[0, 32768]`. A soma de 32768 vira −32768 em int16 e mantém seu quadrado. Assim, `U = (P + Mr + Mc)²` limita superiormente o quadrado de qualquer candidato da passagem. Quando a faixa de correlações ou o certificado falha, a passagem fica inelegível. [Certificado de energia](EXP-082-pulse-gram-positive.md)

O certificado fornece `L = floor(h[0]²/(2q)) − 10 > 0` como piso da energia. A comparação `U*Eg ≤ L*Sg`, em int64, equivale a `U ≤ floor(L*Sg/Eg)` e evita a divisão. Se vale, nenhum candidato vence o incumbente global. O Fused só atualiza o vencedor global em comparação estrita. A igualdade preserva o vencedor anterior e seus índices. A observação usa o incumbente disponível antes de cada passagem. Como sua razão só cresce no domínio certificado, um incumbente anterior também dá um limite válido, com possibilidade de perder descartes.

O teste pode ser colocado antes de preparar as energias e executar as 64 avaliações da passagem. O custo de um teste por passagem evita os limites por linha do EXP-073. Nesta rodada, a opção `LAB_RESEARCH_PULSE_PASS_COUNT` habilitou a contagem na família Fused e o adaptador Annex A publicou as contagens. A preparação e as comparações do Fused foram executadas normalmente para auditar o limite.

## Resultado

| Entrada | Passagens elegíveis | Perderam para o incumbente ou empataram | Descarte previsto | Incidência |
|---|---:|---:|---:|---:|
| Annex A | 49.656 | 34.670 | 1.189 | 2,3945% |
| LibriSpeech EN | 43.254 | 29.600 | 3 | 0,0069% |
| MLS PT | 110.970 | 74.894 | 371 | 0,3343% |

Todas as passagens após a primeira por subquadro foram elegíveis. A auditoria observou zero falsos descartes. O teste AVX2 passou em 163.840 correlações e 8.192 buscas por variante, com casos de empate, limite de energia e wrap da correlação. O trace de 21.504 quadros reproduziu PCM, bitstream e estados do decoder de bcg729. Os 17.536 quadros de Annex A e os bitstreams de EN e PT também coincidiram com bcg729. [Contagens, hashes e comparação por vetor](evidence/exp-092-pass-observation.zip)

**Decisão.** Encerrar o limite de passagem inteira com esse piso. Ele capturou menos de 0,5% das passagens que perderam ou empataram em cada corpus de voz. A triagem avaliou incidência e exatidão, sem medição de CPU.
