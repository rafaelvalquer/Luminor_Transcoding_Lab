"""Versioned test presets. All values are editable in UI before execution."""
VERSION='0.4.0'
BASE={'calls':200,'workers':1,'seconds':30,'warmup':5,'ptime':20,'batch':8,'seed':174,'repeat':3,'mode':'throughput','law':'pcma','traffic':'aligned','audio':'synthetic','direction':'encode','affinity':True,'sweep':False,'profile':False}
CORE=['baseline','scalar','avx2-single','avx2-multi','avx2-lpc-fast','avx2-multi-fast','avx2-pitch','avx2-fixed','avx2-adaptive','avx2-combined','avx2-combined-multi','avx2-auto']
BATCH=['baseline','avx2-multi','avx2-multi-fast','avx2-combined-multi','avx2-auto']
SHORT=['baseline','scalar','avx2-pitch','avx2-fixed','avx2-adaptive','avx2-combined','avx2-combined-multi','avx2-auto']
RESEARCH_ENGINES = {
 'baseline-o3': ('baseline-o3', 'B0 · bcg729 O3', 'control'),
 'baseline-lto-control': ('baseline-lto', 'bcg729 LTO portátil', 'control'),
 'baseline-native-lto': ('baseline-native-lto', 'bcg729 Native+LTO', 'control'),
 'pulse-pairs-fused-lto': ('pulse-pairs-fused-lto', 'Pulse Pairs Fused', 'experimental'),
 'pulse-pairs-indexed-target-native-lto': ('pulse-pairs-indexed-target-native-lto', 'Indexed Target Native+LTO', 'experimental'),
 'pulse-pairs-bounded-lto': ('pulse-pairs-bounded-lto', 'Poda exata de linhas', 'experimental'),
 'decoder-batch-avx2-pairs-lto': ('decoder-batch-avx2-pairs-lto', 'Decoder AVX2 em pares', 'experimental'),
 'decoder-batch-avx2-persistent-lto': ('decoder-batch-avx2-persistent-lto', 'Decoder AVX2 com histórico persistente', 'experimental'),
 'pulse-pairs-fused-decoder-pairs-residual-lto': ('pulse-pairs-fused-decoder-pairs-residual-lto', 'Fused, síntese em pares e resíduo AVX2', 'experimental'),
 'pulse-pairs-indexed-target-decoder-pairs-native-lto': ('pulse-pairs-indexed-target-decoder-pairs-native-lto', 'Indexed Target e síntese em pares', 'experimental'),
 'postfilter-residual-avx2-pairs-native-lto': ('postfilter-residual-avx2-pairs-native-lto', 'Resíduo AVX2 e síntese em pares', 'experimental'),
 'postfilter-residual-avx2-short-term-native-lto': ('postfilter-residual-avx2-short-term-native-lto', 'Síntese de curto prazo do pós-filtro', 'experimental'),
}
def preset(id,name,description,engines,*,matched=False,**kwargs):
 c={**BASE,**kwargs,'engines':engines}; c['max_calls']=kwargs.get('max_calls',c['calls'])
 return {'id':id,'name':name,'description':description,'config':c,**({'matched':True} if matched else {})}
PRESETS=[
 preset('quick','01 · Triagem rápida','Encoder, baseline e novos hotspots. Sem agendamento.',SHORT,seconds=10,warmup=2,repeat=2),
 preset('encoder','02 · Encoder — completo','Compara todos os backends, inclusive LPC da v0.1.',CORE),
 *[preset(f'mc{b}',f'03 · Multi-channel MC{b}',f'Mesma carga com lote {b}; compara as duas gerações de LPC e versão combinada.',BATCH,batch=b) for b in (4,8,16)],
 preset('decode','04 · Decoder — controle','Não esperamos ganho: decoder não foi vetorizado. Detecta viés ou overhead.', ['baseline','scalar','avx2-combined'],direction='decode'),
 preset('both-throughput','05 · Bidirecional throughput','Codec nos dois sentidos, sem timer.', ['baseline','scalar','avx2-combined','avx2-combined-multi','avx2-auto'],direction='both'),
 preset('rt100','06 · Tempo real 100','Carga inicial conservadora, chegada escalonada.', ['baseline','scalar','avx2-combined','avx2-combined-multi','avx2-auto'],calls=100,mode='realtime',traffic='staggered',direction='both',seconds=60),
 preset('rt200','07 · Tempo real 200','Reproduz a carga anterior; separa fila, timer e serviço.', ['baseline','scalar','avx2-single','avx2-multi','avx2-combined','avx2-combined-multi','avx2-auto'],mode='realtime',traffic='staggered',direction='both',seconds=60),
 preset('rt-aligned','08 · Rajadas 200','Mesma carga de tempo real com chegada sincronizada.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],mode='realtime',direction='both',seconds=60),
 preset('profile-encode','09 · Profiling interno encoder','Execução instrumentada, separada dos benchmarks de capacidade.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],profile=True,seconds=10,warmup=2,repeat=1),
 preset('profile-both','10 · Profiling bidirecional','Divide custo por função em ambos os sentidos.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],profile=True,direction='both',seconds=10,warmup=2,repeat=1),
 preset('compiler','11 · Otimizações GCC','O3 original, O2, native, no-vector, LTO e PGO (se compilado e validado).', ['baseline','baseline-o2','baseline-native','baseline-novec','baseline-lto','baseline-pgo']),
 preset('exp-codebook','Fixed Codebook v0.6','Contraste LTO portátil do encoder.',
        ['baseline-lto-control','pulse-pairs-fused-lto','pulse-pairs-bounded-lto'],seconds=5,warmup=2,repeat=10),
 preset('exp-decoder','Decoder em lote v0.6','Controle LTO portátil e síntese em pares com ou sem histórico persistente.',
        ['baseline-lto-control','decoder-batch-avx2-pairs-lto','decoder-batch-avx2-persistent-lto'],
        direction='decode',seconds=5,warmup=2,repeat=10),
 preset('exp-xeon-c7','Composição C7 do Xeon','Triagem bidirecional com LTO portátil e um núcleo físico.',
        ['baseline-lto-control','pulse-pairs-fused-decoder-pairs-residual-lto'],
        matched=True,affinity_policy='physical',direction='both',seconds=5,warmup=2,repeat=10),
 preset('exp-ryzen-c4','Composição C4 do Ryzen','Triagem bidirecional com Native+LTO e um núcleo físico.',
        ['baseline-native-lto','pulse-pairs-indexed-target-decoder-pairs-native-lto'],
        matched=True,affinity_policy='physical',direction='both',seconds=5,warmup=2,repeat=10),
 preset('exp-postfilter-short-term','Síntese de curto prazo no pós-filtro','Contraste em decode Native+LTO com resíduo e síntese LPC em pares no controle.',
        ['postfilter-residual-avx2-pairs-native-lto','postfilter-residual-avx2-short-term-native-lto'],
        matched=True,affinity_policy='physical',direction='decode',seconds=5,warmup=2,repeat=10),
 preset('pcmu','12 · Validação PCMU','Verifica segunda lei G.711 sob carga.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],law='pcmu',direction='both'),
 preset('silence','13 · Silêncio (VAD off)','Áudio zero; processamento continua ativo.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],audio='silence',direction='both'),
 *[preset(f'cores{n}',f'14 · Escala {n} workers',f'Throughput bidirecional com {n} workers.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],workers=n,calls=200*n,direction='both') for n in (1,2,4,8,16)],
 *[preset(f'capacity{n}',f'15 · Capacidade {n} workers','Busca progressiva até o limite configurado. Pode exigir muitas execuções.', ['baseline','avx2-combined','avx2-combined-multi','avx2-auto'],workers=n,calls=25*n,max_calls=1000*n,mode='realtime',traffic='staggered',direction='both',seconds=30,repeat=1,sweep=True) for n in (1,2,4,8)],
 *[preset(f'integrity-{stage}',label,'Carga bidirecional sem checksum ou telemetria.', ['baseline','avx2-combined'],pipeline=stage,telemetry=False,checksum=False,direction='both',seconds=5,warmup=2)
   for stage,label in (('codec','Codec puro'),('g711','Codec e G.711'),('channel','Codec e canais'),('full','Pipeline em memória'))],
 preset('integrity-scheduler','Scheduler isolado','Gera chegadas e mede deadlines sem executar codecs.', ['baseline'],pipeline='scheduler',mode='realtime',direction='both',traffic='staggered',seconds=5,warmup=2),
 *[preset('topology-'+policy,'Afinidade '+label,'Carga constante por worker.', ['baseline','avx2-combined'],calls=400,workers=2,affinity_policy=policy,direction='both',seconds=5,warmup=2)
   for policy,label in (('none','livre'),('physical','física'),('smt','SMT'))],
]
BY_ID={p['id']:p for p in PRESETS}
SUITES=[{'id':'quick','name':'Triagem rápida','ids':['quick','profile-encode']}, {'id':'research','name':'Pesquisa completa (recomendado)','ids':['encoder','mc4','mc8','mc16','decode','both-throughput','rt100','rt200','rt-aligned','profile-encode','profile-both','compiler','pcmu','silence']},{'id':'multicore','name':'Escalabilidade multicore','ids':['cores1','cores2','cores4','cores8','cores16']},{'id':'capacity','name':'Capacidade sustentável','ids':['capacity1','capacity2','capacity4','capacity8']}]
SUITES += [
 {'id':'integrity','name':'Integridade das medições','ids':[p['id'] for p in PRESETS if p['id'].startswith('integrity-')]},
 {'id':'topology','name':'Topologia e afinidade','ids':[p['id'] for p in PRESETS if p['id'].startswith('topology-')]},
 {'id':'v06','name':'Experimentos v0.6','ids':['exp-codebook','exp-decoder']},
 {'id':'v061','name':'Contrastes exatos v0.6.1','ids':['exp-xeon-c7','exp-ryzen-c4','exp-postfilter-short-term']},
]
