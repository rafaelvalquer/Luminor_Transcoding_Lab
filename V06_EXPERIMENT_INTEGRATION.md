# Integração seletiva dos experimentos

O worktree `codex/v06-integration` partiu da main v0.4.0. A transferência trouxe os cinco relatórios históricos, os registros EXP-067 e EXP-068 e o código autônomo do EXP-067. O código recuperado fica em `research/prototypes/`, fora dos targets regulares. O relatório de segurança original continua referenciado pelo commit `58db081` na branch de pesquisa.

O EXP-067 será reproduzido como microkernel antes de entrar no fluxo experimental do decoder. A comparação de integração terá três braços quando aplicável. O decoder original mede B1, o escalonamento por subquadro com síntese escalar mede o custo da reorganização, e o braço AVX2 mede a contribuição da vetorização. A promoção exige o decoder completo, PCM e estado equivalentes, transcodificação G.729 → G.711 e bidirecional, com medições separadas de transposição.

O EXP-068 permanece registrado como triagem rejeitada. O código dessa triagem é um artefato ausente na referência remota. Não foi incorporado ao build. Fixed-G1-RCM N=4 e branch-and-bound exato exigem experimentos distintos, critérios de aceitação próprios e identificadores livres no registro global.
