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

O gate GCC Linux treina as duas builds PGO de forma independente, confirma as flags de geração e consumo e compara o trace integral de bitstream, PCM e estado do decoder com B0. O treino padrão do CI é sintético e curto. Para avaliar custo, use um corpus independente do treinamento, afinidade e parâmetros comuns e repetições pareadas. Preserve `manifest.json`, perfis, logs e comandos das duas fases. A revisão independente precede qualquer atualização de B1. A medição de desempenho está pendente.
