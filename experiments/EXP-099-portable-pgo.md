# EXP-099 · PGO portátil no bcg729 upstream

O controle `baseline-pgo-portable` usa o mesmo bcg729 upstream e o mesmo O3 portátil de `baseline-o3`. A compilação de treino acrescenta instrumentação ao codec. A compilação final consome apenas o perfil do alvo correspondente, com erros de perfil ausente ou incompatível tratados como falhas da build. `baseline-pgo` e `baseline-pgo-lto` conservam `-march=native`.

| Contraste | Pergunta |
|---|---|
| O3 portátil → PGO portátil | Quanto muda com o perfil sob a mesma política de ISA? |
| LTO portátil → PGO portátil | Qual estratégia oferece o menor custo nesse corpus e configuração? |
| PGO portátil → Native+PGO | Qual é o efeito adicional da seleção de ISA e microarquitetura nativas? |

```bash
python3 tools/prepare.py
python3 tools/compiler_matrix.py --family baseline --variant o3 --variant lto \
  --variant pgo-portable --variant pgo --training-wav treino/voz-pt.wav --work-dir build/exp099
```

O gate GCC Linux treina as duas builds PGO de forma independente, confirma as flags de geração e consumo e compara o trace integral de bitstream, PCM e estado do decoder com B0. O treino padrão do CI é sintético e curto. Para avaliar custo, use um corpus independente do treinamento, afinidade e parâmetros comuns e repetições pareadas. Preserve `manifest.json`, perfis, logs e comandos das duas fases. A revisão independente precede qualquer atualização de B1.

## Resultado no Xeon com voz

O snapshot `5edff9b` compilou os quatro controles com GCC 14.2 da toolchain privada. Verificamos `-fprofile-generate` e `-fprofile-use` no codec dos dois braços de PGO, `-march=native` somente no braço Native+PGO e 25 arquivos de perfil por alvo. Todos os controles reproduziram os 21.504 quadros de PCM e bitstream e os 41.438.208 bytes de estado de B0.

Cada direção teve 40 ensaios de 5 s após 2 s de aquecimento, dez rodadas alternadas de quatro braços, 200 chamadas PCMA e um worker na CPU 0. A voz MLS PT fez parte do treino, e a medição usou o WAV LibriSpeech EN independente do EXP-093.

| Controle bcg729 | Encode, µs/quadro | Decode, µs/quadro | Bidirecional, µs/quadro |
|---|---:|---:|---:|
| O3 portátil | 20,501 | 4,467 | 12,584 |
| LTO portátil | 19,773 | 4,453 | 12,243 |
| Native+PGO | 22,078 | 4,372 | 13,378 |
| PGO portátil | 20,471 | 4,239 | 12,503 |

O PGO portátil economizou 4,86% de CPU no decode frente ao LTO portátil [4,65%, 4,99%], com mediana de 235.878 quadros/s. Frente ao O3 portátil, o efeito do PGO foi inconclusivo no encode e economizou 0,69% no bidirecional [0,57%, 0,82%]. O contraste contra LTO no bidirecional ficou inconclusivo [−2,47%, 2,85% para a economia do PGO]. LTO portátil segue como B1 bidirecional validado e PGO portátil é o melhor controle de decode nesta grade. [Manifesto e métricas dos 120 ensaios](evidence/exp-099-portable-pgo-xeon.zip)
