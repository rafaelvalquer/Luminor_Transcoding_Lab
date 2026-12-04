# Pesquisa matemática do Fixed Codebook

## Fixed-G1-RCM N=4

Ordene cada posição pela contribuição `d² / Φii`, fixe a melhor global e use até quatro candidatos de cada uma das demais pistas lógicas. A pista lógica final reúne as posições das pistas 3 e 4. Isso produz até 64 combinações por subquadro. A ordenação por melhor contribuição individual pode mudar os pulsos e, portanto, requer medir qualidade e interoperabilidade em português, inglês e ruído. O ensaio subjetivo publicado usou N=2 e um corpus diferente. [Ku, Yeh e Hwang, 2014](https://doi.org/10.1186/s13636-014-0030-9)

## Poda exata da etapa final

Preserve as quatro passagens, os candidatos da primeira etapa e a ordem de linhas e colunas. Em um grupo ainda não visitado, escreva a energia de cada coluna como a soma modular da parte fixa da linha, do termo da coluna e da célula Phi. Limites inferior `L` e superior `H` calculados em 64 bits pelas somas dos extremos certificam todas as energias quando `1 <= L <= H <= INT32_MAX`. A aritmética módulo 2³² produz a mesma energia final para essas somas.

Quando os extremos não atravessam o intervalo signed de 16 bits da correlação, o maior quadrado entre os dois extremos limita `C²` por `U`. O teto universal de `2³⁰` também cobre a correlação modular. Com energia positiva do incumbente `Eb` e quadrado `Sb >= 0`, a condição `U*Eb <= L*Sb` descarta o grupo. Todas as folhas teriam `C²*Eb <= E*Sb` e todas perderiam o teste estrito de atualização. O empate conserva as coordenadas anteriores. Se a certificação de energia falhar, a visita original passa por todas as folhas da linha na ordem original.

Teste empate, cruzamento de INT16_MAX, fronteiras de INT32_MAX e energias mistas ou não positivas. Meça folhas evitadas antes do cálculo da linha e compare o custo sem instrumentação com o filtro AVX2 atual.
