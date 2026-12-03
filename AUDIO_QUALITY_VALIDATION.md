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

As comparações demonstram equivalência ao bcg729 nas sequências executadas. Os estados internos são exercitados por sequências e lotes independentes. A conformidade oficial exige vetores ITU-T, e a avaliação de voz exige amostras representativas licenciadas, validação de interoperabilidade e, para hipóteses que alterem bitstream, avaliação perceptual e de não inferioridade. Essas etapas continuam pendentes. [G.729 e material suplementar](https://www.itu.int/ITU-T/recommendations/rec.aspx?rec=11675) · [Revisão de dados e estudos](SCIENTIFIC_LITERATURE_REVIEW.md)

A variante `fixed-wrap-o3` passou na comparação integral com o bcg729 e na execução com UBSan sem recuperação no Docker. A versão da ITU de 2012 inclui dez séries Annex A em PCM16 little-endian e bitstream serializado em palavras de 16 bits. O arquivo foi obtido localmente com SHA-256 `979680ff3b52b13a5701453178efd32b53e340114638fd330fdb6669eec86620`. A comparação com esses vetores oficiais segue pendente. [EXP-047](experiments/EXP-047.md) · [Pacote oficial G.729](https://www.itu.int/rec/T-REC-G.729-201206-I/en)
