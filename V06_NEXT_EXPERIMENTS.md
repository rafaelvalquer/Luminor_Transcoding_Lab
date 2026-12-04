# Próximos experimentos

1. Investigar a interferência de escalonamento no Xeon. A confirmação na segunda vCPU ficou sem carga aprovada. Reservar estabilidade de 30 minutos para a carga que passar as três repetições, com prioridade e timer fixos.
2. Comparar o decoder AVX2 em pares sob pacing e com estados SoA persistentes. Medir ocupação dos lotes e perfil das etapas na mesma carga.
3. Medir CPU da aproximação N=4 e da poda exata. Obter ViSQOL nos renderizados e comparar a sensibilidade por locutor, idioma e condição.
4. Completar a grade de CCD e SMT no Ryzen e comparar processos independentes e afinidade automática. Preservar os ensaios de 120 s da v0.4 como referência.

As frentes e critérios de saída estão no [backlog vivo](research/RND_BACKLOG.md).
