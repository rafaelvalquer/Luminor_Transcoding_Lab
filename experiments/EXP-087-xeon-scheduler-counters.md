# EXP-087 · Escalonamento e steal no Xeon

O EXP-077 encontrou violações de prazo com baixa CPU, inclusive ao isolar o temporizador em outra vCPU. A nova campanha mede o mesmo caminho de pacing com e sem trabalho calibrado. A colocação de dois workers na VM de um núcleo usa os dois irmãos SMT. Cada ensaio registra a afinidade efetiva e coleta os deltas de `/proc/stat`, PSI de CPU e `cpu.stat` do escopo Linux e dos ancestrais antes e depois do processo. A janela desses contadores inclui inicialização e aquecimento. PSI e cgroups ancestrais também incluem outros processos.

Use `tools/measure_research.py scheduler` com `lab-baseline` e repetições pareadas. Preserve frequência de chegadas e trabalho calibrado no contraste entre temporizadores. Compare violações de prazo, perdas, latência P99/P999 de despertar e fila, steal na CPU fixada e throttling do cgroup. Um delta zero ou um contador ausente deve ficar explícito, pois a VM pode esconder parte do tempo do hipervisor. A hipótese de interferência precisa de repetição suficiente para distinguir associação de causa.

Nenhuma carga de teste será reconhecida como sustentável até passar três repetições sem perda ou atraso e a confirmação de 30 minutos. A campanha usa somente os processos e escopos do laboratório.
