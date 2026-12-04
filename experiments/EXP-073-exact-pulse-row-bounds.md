# EXP-073 · Poda exata de linhas na busca final de pulsos

## Hipótese

O candidato opt-in `pulse-pairs-bounded` parte de `pulse-pairs-fused`. As quatro passagens do encoder, a etapa anterior da busca e a ordem dos candidatos permanecem iguais. Durante a cópia dos dois blocos Phi, registra os extremos de cada linha para reutilizá-los nas duas visitas ao bloco. Em cada visita, calcula uma vez os extremos da correlação e da energia de coluna. Uma condição verificável pode descartar as oito folhas de uma linha antes de calcular suas energias modulares, seus quadrados e a máscara AVX2.

## Certificação e desempate

Para a coluna `j`, defina a soma assinada ordinária `s[j] = E_linha + E_coluna[j] + Phi[linha][j]`. Os extremos independentes dos dois termos variáveis formam os limites `L <= s[j] <= H`. As somas dos limites são calculadas em 64 bits. Se `1 <= L <= H <= INT32_MAX`, a representação assinada do resultado módulo 2³² coincide com `s[j]`, mesmo que uma soma intermediária tenha transbordado.

Antes do wrap de 16 bits, o intervalo das correlações é a soma da correlação da linha com os extremos das colunas. Quando ambos os extremos estão em `[INT16_MIN, INT16_MAX]`, o quadrado da maior magnitude limita todos os quadrados por `U`. Caso o intervalo ultrapasse esse domínio, usa-se o teto de 2³⁰ de qualquer quadrado de um inteiro assinado de 16 bits.

Para um incumbente com energia positiva `Eb` e quadrado não negativo `Sb`, a condição `U*Eb <= L*Sb` implica `C[j]²*Eb <= E[j]*Sb` em toda a linha. Os produtos cabem em 64 bits. Como o encoder só substitui o incumbente por uma comparação estrita, nem empates nem coordenadas do vencedor mudam. Uma linha sem certificado passa pelo avaliador AVX2 da fundida, incluindo a visita sequencial original quando há energia zero ou negativa.

## Validação e ensaio

O teste `pulse-pairs-test` compara a variante com a busca escalar em ordem original. Os casos dirigidos incluem empate, correlações nos dois limites de wrap, energia mista, zero, negativa, incumbente degenerado, fronteira de `INT32_MAX` e wrap nos dois sentidos. O teste soma linhas descartadas em casos isolados com instrumentação. O alvo de desempenho usa o mesmo avaliador com a instrumentação desativada em compilação.

```powershell
python tools/prepare.py
python tools/compiler_matrix.py --work-dir build/exp073 --family baseline --family pulse-pairs-fused --family pulse-pairs-bounded --variant lto --jobs 1
```

O contraste primário usa O3 e LTO portáteis, o mesmo corpus e a mesma afinidade para B1, fundida e poda. A triagem mede CPU por quadro e throughput em codificação e fluxo bidirecional. O número de folhas descartadas pelo limite de linha corresponde a oito por linha descartada; a fundida já evita parte das comparações escalares por meio de sua máscara. Os números de poda do oráculo sintético não estimam o comportamento do corpus de voz.

Resultado e decisão aguardam a validação diferencial do codec completo e os ensaios pareados. Qualquer regressão observada ficará registrada com a configuração que a produziu.
