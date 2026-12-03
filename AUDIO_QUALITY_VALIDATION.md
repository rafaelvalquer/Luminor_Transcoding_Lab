# Validação de áudio

Os testes nativos percorrem silêncio e alternância entre PCM mínimo e máximo em canais independentes, com lotes de 1, 4, 8, 13 e 16 canais. A verificação da aplicação compara bitstream e PCM em cada quadro contra o caminho de controle e compara o hash do trace de referência entre executáveis.

O verificador da matriz usa dois executáveis e compara todos os bytes de saída contra o upstream. O corpus de validação inclui sinais periódicos, ruído, impulsos, silêncio, clipping, sequências estado-dependentes, VAD, SID e erasure controlado. O trace de referência contém 21.504 registros de quadros, incluindo 19.778 quadros de fala, 256 de SID e 1.470 sem transmissão. O stream serializado tem 3.660.436 bytes e SHA-256 `3eea34eacf886294f9211503180c95bf5c571fe55bdc1310ea1c4f45292ceff1`.

| Ambiente | Validações realizadas |
|---|---|
| Windows · GCC 16.2 | SIMD, G.711 exaustivo, engines principais e instrumentadas, variantes estáticas, Native+LTO, PGO e Phi Hoist |
| Docker Debian 13 · GCC | CTest, G.711, 12 backends e um ensaio bidirecional de uma chamada |
| Docker Debian 13 · Clang | Baseline O3 e Combined Static O3 comparados byte a byte em 21.504 quadros |

### Sanitizers no Docker

A build Debug com Clang 19.1.7, AddressSanitizer e UndefinedBehaviorSanitizer completou seis testes CTest, dez testes Python e a verificação diferencial. O UBSan registrou overflow de inteiros com sinal na busca adaptativa e na quantização LSP, além de deslocamento à esquerda de valor negativo na quantização de ganho. Os quatro pontos do upstream também apareceram nas árvores candidatas e instrumentadas. A execução usou o modo de recuperação do UBSan e preservou o baseline upstream para comparação. A equivalência obtida no corpus e o status dos testes deixam em aberto a correção numérica desses caminhos. [Diagnósticos do UBSan](results/docker-linux-amd-5950x/run-20261203T025444Z-89cd38ed/output/verify.log)

### Comparação com a referência Annex A

A variante `fixed-wrap-o3` reproduziu a saída do bcg729 em todos os 17.536 quadros dos vetores Annex A de 2012, tanto no Windows quanto no Docker com UBSan sem recuperação. As duas builds divergiram da saída publicada pela ITU em 8.272 de 8.276 quadros codificados e 9.257 de 9.260 quadros decodificados. O código oficial recompilado reproduziu as 17 séries e decodificou os 8.276 quadros do bcg729 com a contagem de amostras esperada. O teste verifica a leitura dos payloads. A avaliação perceptual e a localização das divergências com a ITU continuam pendentes. [EXP-048](experiments/EXP-048.md) · [Pacote oficial G.729](https://www.itu.int/rec/T-REC-G.729-201206-I/en)

A variante `phi-fused-o3` também reproduziu os 17.536 quadros do bcg729 no Docker sob UBSan sem recuperação. O teste direto da matriz Phi verificou 256 vetores, cinco escalas e todas as células. [EXP-050](experiments/EXP-050.md)

`pitch-parallel-avx2` e `pulse-pairs-avx2` reproduziram o bcg729 em 17.536 quadros Annex A e 7.209 quadros de oito locutores do LibriSpeech. Os dois decodificadores consumiram os payloads um do outro no teste com voz. As entradas oficiais e a voz passaram pela mesma saída de pré-processamento nos dois encoders. Os coeficientes LPC já divergiram entre bcg729 e ITU. [EXP-055](experiments/EXP-055.md)

O LPC multicanal com histórico SoA reproduziu o trace integral em Windows, Docker e Xeon. O gate de autoteste também cobre `avx2-soa` nas builds normal e instrumentada. [EXP-056](experiments/EXP-056.md)
