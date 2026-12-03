# Windows e Linux

| Ambiente | Ferramentas e hardware | Evidência |
|---|---|---|
| Windows nativo | AMD Ryzen 9 5950X, GCC 16.2, CMake/Ninja | Benchmark de saturação em memória e tempo real, topologia física, testes SIMD e G.711, traces diferenciais |
| Docker Desktop Linux | Debian 13 e AMD Ryzen 9 5950X, GCC 14.2 e Clang | Compilação, CTest, execução de uma chamada, validação do Combined Static e importação de profiling |
| AWS Linux | Debian 13.8, Xeon 8259CL, duas vCPUs SMT numa VM KVM, GCC 14.2 | Descoberta SSH. A sessão recebeu uma rejeição da revisão automática para o envio de código e da ferramenta privada |

O Docker usa a CPU AMD disponibilizada pelo Docker Desktop. O Ryzen tem AVX2 e a validação local cobre esse caminho. Na AWS, o GCC resolveu `-march=native` como `skylake-avx512` e deixou VNNI desabilitado, coerente com as flags expostas pela VM. Um binário compilado com outras premissas de ISA requer verificação de compatibilidade antes de executar.

Os testes Docker verificaram equivalência nos vetores do laboratório. As máquinas, compiladores e condições de execução diferem. Uma comparação quantitativa Windows/Linux ainda precisa de experimentos pareados com arquivos idênticos, instrumentação, afinidade e versões de compilador registradas. [Fluxo de execução e coleta](tools/LINUX_LAB.md)
