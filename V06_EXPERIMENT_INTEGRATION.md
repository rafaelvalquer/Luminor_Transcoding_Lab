# Integração seletiva dos experimentos

O worktree `codex/v06-integration` partiu da main v0.4.0. A transferência trouxe os cinco relatórios históricos, os registros EXP-067 e EXP-068 e o código autônomo do EXP-067. O código recuperado fica em `research/prototypes/`, fora dos targets regulares. O relatório de segurança original continua referenciado pelo commit `58db081` na branch de pesquisa.

O EXP-067 será reproduzido como microkernel antes de entrar no fluxo experimental do decoder. A comparação de integração terá três braços quando aplicável. O decoder original mede B1, o escalonamento por subquadro com síntese escalar mede o custo da reorganização, e o braço AVX2 mede a contribuição da vetorização. A promoção exige o decoder completo, PCM e estado equivalentes, transcodificação G.729 → G.711 e bidirecional, com medições separadas de transposição.

O EXP-068 permanece registrado como triagem rejeitada. O código dessa triagem é um artefato ausente na referência remota. Não foi incorporado ao build. Fixed-G1-RCM N=4 e branch-and-bound exato exigem experimentos distintos, critérios de aceitação próprios e identificadores livres no registro global.

## Painel com builds de pesquisa

O painel carrega uma build de matriz a partir de `LUMINOR_BUILD_DIR`. Confere o SHA-256 de cada executável contra o manifesto de trace no diretório pai e oferece somente os braços exatos validados para a CPU local. A tela marca controles e candidatos experimentais e mostra a quantidade de quadros do trace. CSV e JSON incluem o hash, a classificação e a cobertura da síntese em lote quando fornecidos. As aproximações continuam nos runners de caracterização com corpus congelado.

```powershell
python tools/prepare.py
python tools/compiler_matrix.py --work-dir build/v06-panel --variant lto --jobs 4 --family baseline --family pulse-pairs-fused --family pulse-pairs-bounded --family decoder-batch-avx2-pairs --family decoder-batch-avx2-persistent
cmake --build build/v06-panel/build --target lab-baseline
$env:LUMINOR_BUILD_DIR=(Resolve-Path build/v06-panel/build).Path
python server.py
```

As suítes de busca de pulsos e decoder usam os alvos comparáveis da matriz. O painel continua vinculando o servidor ao loopback. O workflow de CI verifica funcionalidade e integridade. Os resultados de CPU e capacidade vêm de campanhas próprias.

A integração `00c5770` incorporou as linhas de pesquisa da v0.6 e deixou cinco arquivos com marcadores de conflito. A recuperação v0.6.1 restabelece a instrumentação opt-in de poda, as famílias do decoder e o resíduo no CI, com validação funcional em três toolchains. [Auditoria da recuperação](V061_INTEGRATION_RECOVERY.md)
