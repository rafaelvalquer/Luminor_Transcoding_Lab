# EXP-076 · Indexed Target no Xeon 8259CL

A variante Indexed Target teve ganho em Ryzen. A hipótese aqui foi generalizar a vantagem ao Xeon sob a mesma compilação dos controles. O Debian 13 e a toolchain privada GCC 14.2 compilaram o bcg729 original, Fused e Indexed Target com O3 e LTO portátil. Os três braços passaram nos 21.504 quadros do trace.

Usamos um worker na CPU lógica 0, 200 chamadas, PCMA e LibriSpeech com fingerprint `28edc477244318f0`. Cada direção teve dez rodadas de 5 s medidos e 2 s de aquecimento, com ordem invertida nas rodadas pares. As 60 execuções conservaram afinidade, corpus, hashes dos binários e direções esperadas.

| Direção | bcg729 (µs/quadro) | Fused (µs/quadro) | Indexed Target (µs/quadro) | Economia de Indexed Target vs bcg729 (IC95%) |
|---|---:|---:|---:|---:|
| Encode | 19,725 | 18,820 | 21,084 | −6,79% [−6,88%, −6,61%] |
| Bidirecional | 12,212 | 11,757 | 13,228 | −8,36% [−9,25%, −8,14%] |

Indexed Target também elevou a CPU relativa a Fused em 12,06% no encode e 12,72% no bidirecional. Fused reduziu a CPU ante bcg729 em 4,66% e 3,72%, respectivamente, na mesma triagem.

**Decisão** — No Xeon, priorizar Fused. O resultado de Indexed Target no Ryzen não se reproduziu neste contraste. A hipótese de atribuir o efeito ao layout ou ao kernel de correlação exige ablações próprias, assim como uma conclusão sobre frequência. [Manifestos e dados brutos](evidence/exp-076-xeon-indexed.zip)
