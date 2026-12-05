"""Local-only benchmark controller. Python 3.10+, standard library only."""
import csv, datetime as dt, hashlib, io, json, os, pathlib, platform, re, subprocess, sys, threading, time, uuid, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from presets import VERSION,PRESETS,BY_ID,SUITES,CORE,RESEARCH_ENGINES
from export_results import csv_bytes,xlsx_bytes
ROOT=pathlib.Path(__file__).resolve().parent; WEB=ROOT/'web'; RESULTS=ROOT/'results'; RESULTS.mkdir(exist_ok=True); DATA=ROOT/'datasets'; DATA.mkdir(exist_ok=True)
BUILD=pathlib.Path(os.environ.get('LUMINOR_BUILD_DIR',ROOT/'build')).resolve()
BIN=BUILD/'bin'; SUFFIX='.exe' if os.name=='nt' else ''
ENVIRONMENTS=('windows-amd-5950x','docker-linux-amd-5950x','aws-intel-8259cl','local')
ENVIRONMENT=os.environ.get('LUMINOR_ENVIRONMENT','local')
if ENVIRONMENT not in ENVIRONMENTS:raise ValueError('LUMINOR_ENVIRONMENT inválido')
BACKENDS={'baseline':'lab-baseline',**{k:'lab-candidate' for k in CORE if k!='baseline'},**{'baseline-'+k:'lab-'+k for k in ('o2','native','novec','lto','pgo')}}
BACKENDS.update({name:'lab-'+values[0] for name,values in RESEARCH_ENGINES.items()})
LOCK=threading.RLock(); STATE={'running':False,'status':'Pronto','progress':{},'current':None,'results':[],'error':'','log':[],'suite':None,'tasks':[],'micro':[],'pausing':False,'can_resume':False}; ACTIVE=None; CANCEL=threading.Event(); PAUSE=threading.Event()
def binary(name): return BIN/(name+SUFFIX)
def info():
    try: d=json.loads(subprocess.check_output([str(binary('lab-baseline')),'--info'],text=True,timeout=5))
    except Exception as e: d={'avx2':False,'logical_cpus':os.cpu_count() or 1,'error':str(e)}
    d.update({'os':platform.platform(),'cpu':os.environ.get('PROCESSOR_IDENTIFIER') or platform.processor() or platform.machine(),'build_ready':all(binary(n).is_file() for n in ('lab-baseline','lab-candidate','lab-profile','lab-candidate-profile')) and read_validation().get('version')==VERSION,'codec':'bcg729 1.1.1 / G.729 Annex A (VAD off)','baseline_scope':'codec-level proxy, not full RTPEngine','validation':read_validation()})
    d['research']=read_research_validation()
    d['version']=VERSION;d['engines']=available_engines(d);d['profiles']=available_engines(d,True)
    d['build_ready']=d['build_ready'] or any(name in RESEARCH_ENGINES for name in d['engines'])
    return d
def read_validation():
    p=BUILD/'validation.json'
    try:return json.loads(p.read_text(encoding='utf-8'))
    except Exception:return {'status':'not_run'}
def read_research_validation():
    try:
        manifest=json.loads((BUILD.parent/'manifest.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        manifest={}
    controls={'windows-amd-5950x':'baseline-native-lto','aws-intel-8259cl':'baseline-lto-control'}
    rows={}
    for name,(kind,label,classification) in RESEARCH_ENGINES.items():
        result=manifest.get('validation',{}).get(f'{kind}/baseline',{})
        expected=result.get('runner_sha256')
        ready=False
        if result.get('passed') is True and result.get('decoder_simd_executed',True) and expected:
            path=binary(BACKENDS[name])
            if path.is_file():
                ready=hashlib.sha256(path.read_bytes()).hexdigest()==expected
        if name==controls.get(ENVIRONMENT):
            label='B1 · '+label
        rows[name]={'label':label,'classification':classification,'ready':ready,
                    'trace_frames':sum(result.get('trace_frames',{}).values()) if ready else 0,
                    'sha256':expected if ready else None,'commit':manifest.get('commit') if ready else None}
    return rows
def available_engines(i,profile=False):
    validation=i.get('validation',{}); statuses=validation.get('profiles' if profile else 'engines',{})
    available=[k for k,v in BACKENDS.items() if k not in RESEARCH_ENGINES and statuses.get(k)=='passed' and (not k.startswith('avx2') or i.get('avx2')) and (not profile or k in CORE) and binary('lab-profile' if profile and k=='baseline' else 'lab-candidate-profile' if profile else v).is_file()]
    if not profile:
        available.extend(name for name,row in i.get('research',{}).items() if row['ready']
                         and (not name.startswith(('decoder-batch-avx2-','pulse-pairs-','postfilter-residual-avx2-')) or i.get('avx2')))
    return available
def clock_snapshot():
    # Firmware/OS reported current MHz, not measured hardware effective frequency.
    try:
        if os.name=='nt':
            import ctypes as C
            class P(C.Structure):_fields_=[(n,C.c_uint32) for n in ('Number','MaxMhz','CurrentMhz','MhzLimit','MaxIdleState','CurrentIdleState')]
            a=(P*(os.cpu_count() or 1))();f=C.WinDLL('PowrProf').CallNtPowerInformation;f.argtypes=[C.c_int,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];f.restype=C.c_long
            if f(11,None,0,C.byref(a),C.sizeof(a))!=0:return {}
            vals=[x.CurrentMhz for x in a if x.CurrentMhz>0]
        else:vals=[int(x.read_text())/1000 for x in pathlib.Path('/sys/devices/system/cpu').glob('cpu[0-9]*/cpufreq/scaling_cur_freq')]
        if vals:return {'mean_mhz':sum(vals)/len(vals),'min_mhz':min(vals),'max_mhz':max(vals),'source':'OS reported MHz (snapshot, not effective frequency)'}
    except Exception:pass
    return {}
def validate(raw):
    if not isinstance(raw,dict): raise ValueError('Configuração inválida')
    d={}; limits={'calls':(1,20000,100),'workers':(1,min(64,os.cpu_count() or 1),1),'seconds':(1,3600,10),'warmup':(0,120,2),'ptime':(10,40,20),'batch':(1,16,8),'seed':(0,2147483647,174),'repeat':(1,10,1)}
    for k,(lo,hi,default) in limits.items():
        v=raw.get(k,default)
        if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi:raise ValueError(f'{k}: use inteiro de {lo} a {hi}')
        d[k]=v
    if d['ptime'] not in (10,20,30,40) or d['workers']>d['calls']:raise ValueError('ptime inválido ou workers > chamadas')
    for k,allowed,default in [('mode',('realtime','throughput'),'realtime'),('law',('pcma','pcmu'),'pcma'),('traffic',('aligned','staggered'),'staggered'),('audio',('synthetic','silence','wav'),'synthetic'),('direction',('both','encode','decode'),'both')]:
        v=raw.get(k,default)
        if v not in allowed:raise ValueError(f'{k} inválido')
        d[k]=v
    d['affinity']=bool(raw.get('affinity',False)); d['wav']=''
    for key,allowed,default in (
        ('pipeline',('full','channel','codec','g711','scheduler'),'full'),
        ('timer',('native','sleep','hybrid'),'native'),
        ('affinity_policy',('none','logical','physical','smt','p-cores','e-cores','numa','manual'),
         'logical' if d['affinity'] else 'none'),
    ):
        value=raw.get(key,default)
        if value not in allowed:raise ValueError(f'{key} inválido')
        d[key]=value
    d['affinity']=d['affinity_policy']!='none'
    d['cpus']=raw.get('cpus','')
    if not isinstance(d['cpus'],str) or len(d['cpus'])>1024 or not re.fullmatch(r'[0-9,:]*',d['cpus']):
        raise ValueError('Lista de CPUs inválida')
    if d['affinity_policy']=='manual' and not d['cpus']:raise ValueError('Informe as CPUs da afinidade manual')
    for key,lo,hi,default in [('numa',-1,65535,-1),('scheduler_work',0,100000,0)]:
        value=raw.get(key,default)
        if type(value) is not int or not lo<=value<=hi:raise ValueError(f'{key} inválido')
        d[key]=value
    for key in ('telemetry','checksum'):
        value=raw.get(key,True)
        if type(value) is not bool:raise ValueError(f'{key} inválido')
        d[key]=value
    if d['audio']=='wav':
        name=raw.get('wav','')
        if not isinstance(name,str) or pathlib.Path(name).name!=name or not name.lower().endswith('.wav') or not (DATA/name).is_file():raise ValueError('WAV não encontrado em datasets/')
        d['wav']=name
    engines=raw.get('engines',['baseline','avx2-single','avx2-multi'])
    if not isinstance(engines,list) or not engines or len(engines)>len(BACKENDS) or any(x not in BACKENDS for x in engines):raise ValueError('Selecione engines válidas')
    decoder_only=('decoder-batch-','postfilter-residual-avx2-')
    if any(name.startswith(decoder_only) for name in engines) and (d['direction']=='encode' or d['pipeline']!='full'):
        raise ValueError('Decoder em lote exige decode ou bidirecional no pipeline completo')
    if d['pipeline']=='scheduler' and any(name.startswith('pulse-pairs-') and '-decoder-' in name for name in engines):
        raise ValueError('Engines combinadas exigem processamento de codec')
    d['engines']=list(dict.fromkeys(engines)); d['profile']=bool(raw.get('profile',False)); d['sweep']=bool(raw.get('sweep',False)); d['max_calls']=raw.get('max_calls',d['calls'])
    if not isinstance(d['max_calls'],int) or not d['calls']<=d['max_calls']<=20000:raise ValueError('Limite de chamadas inválido')
    if d['sweep'] and (d['mode']!='realtime' or d['profile'] or d['pipeline']!='full' or not d['telemetry']):
        raise ValueError('Busca de capacidade exige pipeline completo em tempo real com telemetria e sem profiling')
    if d['pipeline'] in ('codec','g711'):
        single={'baseline','scalar','avx2-pitch','avx2-fixed','avx2-adaptive','avx2-combined'}
        if d['mode']!='throughput' or d['profile'] or any(k not in single and not k.startswith('baseline-') for k in d['engines']):
            raise ValueError('Controle de codec exige throughput, engines de canal único e execução sem profiling')
    if d['profile'] and any(k not in CORE for k in d['engines']):raise ValueError('Profiling disponível apenas nas engines principais')
    return d
def append_log(s):
    with LOCK: STATE['log']=(STATE['log']+[str(s)[-1000:]])[-30:]
def file_sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()

def git_commit():
    try:return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL,timeout=2).strip()
    except (OSError,subprocess.SubprocessError):return None

def save_result(r):
    write_json(RESULTS/ENVIRONMENT/(r['id']+'.json'),r)
def history():
    records=[]
    sources=[(p,'historical') for p in RESULTS.glob('*.json')]
    sources.extend((p,env) for env in ENVIRONMENTS for p in (RESULTS/env).rglob('*.json'))
    for p,environment in sources:
        try:
            record=json.loads(p.read_text(encoding='utf-8'))
            if not isinstance(record,dict) or not {'id','run_id','engine','timestamp','config','metrics'}<=record.keys():continue
            record.setdefault('environment',environment)
            records.append(record)
        except (OSError,ValueError):pass
    records.sort(key=lambda r:r['timestamp'],reverse=True)
    return records
def run_one(c,engine,calls,rep,run_id,suite_id,preset_name):
    global ACTIVE
    exe=binary('lab-profile' if c['profile'] and engine=='baseline' else 'lab-candidate-profile' if c['profile'] else BACKENDS[engine]);backend='baseline' if engine.startswith('baseline') or engine in RESEARCH_ENGINES else engine;args=[str(exe),'--backend',backend,'--calls',str(calls)]
    for k in ('workers','seconds','warmup','ptime','batch','seed','mode','law','traffic','audio','direction'):args+=['--'+k,str(c[k])]
    args+=['--affinity',c['affinity_policy'],'--pipeline',c['pipeline'],'--timer',c['timer'],
           '--telemetry',str(int(c['telemetry'])),'--checksum',str(int(c['checksum'])),
           '--scheduler-work',str(c['scheduler_work'])]
    if c['cpus']:args+=['--cpus',c['cpus']]
    if c['numa']!=-1:args+=['--numa',str(c['numa'])]
    if c['wav']:args+=['--wav',str(DATA/c['wav'])]
    with LOCK:
        if CANCEL.is_set():return None
        STATE['current']={'engine':engine,'calls':calls,'repeat':rep,'seconds':c['seconds'],'warmup':c['warmup'],'preset':preset_name,'run_id':run_id,'profile':c['profile']};STATE['progress']={};STATE['status']='Preparando áudio e contextos'
        clock_before=clock_snapshot()
        ACTIVE=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1,cwd=ROOT)
        proc=ACTIVE
    result=None
    try:
        for line in proc.stdout:
            if CANCEL.is_set():break
            try:ev=json.loads(line)
            except ValueError:append_log(line.strip());continue
            if ev.get('type')=='result':result=ev
            elif ev.get('type')=='progress':
                with LOCK:STATE['progress']=ev;STATE['status']='Executando benchmark'
            elif ev.get('type')=='phase':append_log(ev.get('message',''))
        if CANCEL.is_set() and proc.poll() is None:proc.terminate()
        code=proc.wait(timeout=10)
        if CANCEL.is_set():return None
        if code!=0 or result is None:raise RuntimeError(f'{engine}: falha código {code}. Consulte o log.')
        result.pop('type',None);r={'id':uuid.uuid4().hex,'run_id':run_id,'timestamp':dt.datetime.now(dt.timezone.utc).isoformat(),'version':VERSION,'environment':ENVIRONMENT,'suite_id':suite_id,'preset_name':preset_name,'engine':engine,'calls':calls,'repeat':rep,'clock_before':clock_before,'clock_after':clock_snapshot(),'config':{k:v for k,v in c.items() if k!='engines'},'machine':info(),'metrics':result}
        if engine in RESEARCH_ENGINES:
            research=r['machine']['research'][engine]
            if not research['ready']:
                raise RuntimeError(f'{engine}: build diverge do manifesto de validação')
            r.update(commit=research['commit'],build_sha256=research['sha256'],
                     qualification=research['classification'],trace_frames=research['trace_frames'])
        else:
            r['commit']=git_commit()
            r['build_sha256']=file_sha256(exe)
        if c['wav']:r['dataset_sha256']=file_sha256(DATA/c['wav'])
        # sustainable = measured deadlines and <85% worker budget; no external network claim
        r['sustainable']=not c['profile'] and c['mode']=='realtime' and c['pipeline']=='full' and result['missing']==0 and result['late']==0 and result['cpu_percent_workers']<=85 and all(w['cpu_percent']<=85 and (not c['affinity'] or w.get('pinned')) for w in result['workers'])
        save_result(r)
        with LOCK:STATE['results'].append(r)
        return r
    finally:
        with LOCK:ACTIVE=None

def execute_case(c,run_id,suite_id,preset_name,previous=()):
    if c['sweep']:
        for engine in c['engines']:
            if CANCEL.is_set() or PAUSE.is_set():return False
            path=RESULTS/'capacity'/f'{run_id}-{engine}.json'
            if path.is_file() and not json.loads(path.read_text(encoding='utf-8'))['cancelled']:continue
            execute_capacity(c,engine,run_id,suite_id,preset_name)
        return not CANCEL.is_set()
    completed={(r['repeat'],r['engine']) for r in previous if r['run_id']==run_id}
    for rep in range(1,c['repeat']+1):
        # rotate order to reduce systematic thermal bias
        engines=c['engines'][((rep-1)%len(c['engines'])):]+c['engines'][:((rep-1)%len(c['engines']))]
        for engine in engines:
            if CANCEL.is_set() or PAUSE.is_set():return False
            if (rep,engine) in completed:continue
            run_one(c,engine,c['calls'],rep,run_id,suite_id,preset_name)
    return not CANCEL.is_set()

def execute_capacity(c,engine,run_id,suite_id,preset_name):
    from statistics import median

    levels={}
    longest={**c,'seconds':min(3600,max(30,2*c['seconds']))}
    minimum=max(3,c['repeat'])
    repetition=0
    confirmed=None

    def sample(load,config,count,stage):
        nonlocal repetition
        trials=[]
        for _ in range(count):
            if CANCEL.is_set():break
            repetition+=1
            record=run_one(config,engine,load,repetition,run_id,suite_id,preset_name)
            if not record:break
            metrics=record['metrics']
            trials.append({'id':record['id'],'approved':record['sustainable'],
                           'late':metrics['late'],'missing':metrics['missing'],
                           'p99_ms':metrics.get('p99_ms'),'cpu_percent_workers':metrics['cpu_percent_workers'],
                           'max_worker_cpu':max(w['cpu_percent'] for w in metrics['workers'])})
        return {'load':load,'stage':stage,'seconds':config['seconds'],'trials':trials}

    def evaluate(load):
        level=sample(load,c,minimum,'screen')
        if 0<sum(t['approved'] for t in level['trials'])<len(level['trials']):
            level['trials']+=sample(load,c,2,'inconsistent')['trials']
        trials=level['trials']
        level['status']=('approved' if all(t['approved'] for t in trials) else
                         'inconsistent' if any(t['approved'] for t in trials) else 'failed') if trials else 'cancelled'
        latency=[t['p99_ms'] for t in trials if t['p99_ms'] is not None]
        level['median_p99_ms']=median(latency) if latency else None
        level['failure_indicators']={name:sum(test(t) for t in trials) for name,test in (
            ('deadline',lambda t:t['late']>0),('missing',lambda t:t['missing']>0),
            ('cpu_budget',lambda t:max(t['cpu_percent_workers'],t['max_worker_cpu'])>85))}
        levels[load]=level
        return level['status']=='approved'

    # Screen the range even when a level fails. Refine locally around the highest
    # repeatable pass, then confirm that pass with longer independent runs.
    low,candidate=0,c['calls']
    while not CANCEL.is_set():
        if evaluate(candidate):low=candidate
        if candidate==c['max_calls']:break
        candidate=min(c['max_calls'],max(candidate+1,int(candidate*1.5)))
    if not low and c['workers'] not in levels and not CANCEL.is_set() and evaluate(c['workers']):
        low=c['workers']
    high=min((n for n in levels if n>low),default=c['max_calls'])
    steps=0
    while low and high-low>max(1,low//20) and not CANCEL.is_set() and steps<6:
        mid=(low+high)//2
        if evaluate(mid):low=mid
        else:high=mid
        steps+=1

    confirmations=[]
    for load in sorted((n for n,v in levels.items() if v['status']=='approved'),reverse=True):
        if CANCEL.is_set():break
        confirmation=sample(load,longest,3,'confirmation')
        confirmations.append(confirmation)
        if len(confirmation['trials'])==3 and all(t['approved'] for t in confirmation['trials']):
            confirmed=load
            break
    result={'engine':engine,'run_id':run_id,'suite_id':suite_id,'method':'sampled_load_levels',
            'confirmed_calls':confirmed,'cancelled':CANCEL.is_set(),
            'uncertainty':'Limite confirmado entre as cargas amostradas. Ruído e cargas não testadas limitam a inferência.',
            'levels':list(levels.values()),'confirmations':confirmations}
    directory=RESULTS/'capacity'
    directory.mkdir(exist_ok=True)
    write_json(directory/f'{run_id}-{engine}.json',result)
    append_log(f"{engine}: capacidade sustentável confirmada em {confirmed} chamadas" if confirmed
               else f"{engine}: capacidade sustentável sem confirmação")
def write_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(path)

def checkpoint():
    path=RESULTS/'queues'/(STATE['suite']['id']+'.json')
    write_json(path,{'version':VERSION,'environment':ENVIRONMENT,'suite':STATE['suite'],
                     'tasks':STATE['tasks'],'status':STATE['status'],'log':STATE['log']})

def saved_queue():
    for path in sorted((RESULTS/'queues').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            data=json.loads(path.read_text(encoding='utf-8'))
            if (data['version']==VERSION and data['environment']==ENVIRONMENT
                and any(t['status']!='done' for t in data['tasks'])):return data
        except (OSError,ValueError,KeyError):pass
    return None

def execute_queue(tasks,suite_id,include_micro=False,previous=()):
    global ACTIVE
    try:
        if include_micro and not CANCEL.is_set():
            try:
                if not binary('simd-micro').is_file() or not info()['avx2']:raise ValueError('AVX2 não disponível')
                with LOCK:
                    STATE['status']='Microbenchmark LPC';ACTIVE=subprocess.Popen([str(binary('simd-micro'))],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace');proc=ACTIVE
                try:
                    out,err=proc.communicate(timeout=90)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.communicate();raise RuntimeError('Microbenchmark excedeu timeout')
                finally:
                    with LOCK:ACTIVE=None
                if not CANCEL.is_set():
                    if proc.returncode:raise RuntimeError(err or 'Falha no kernel')
                    result=json.loads(out);directory=RESULTS/'micro';directory.mkdir(exist_ok=True);(directory/(suite_id+'.json')).write_text(json.dumps({'suite_id':suite_id,'version':VERSION,'metrics':result},indent=2),encoding='utf-8')
                    with LOCK:STATE['micro']=result
                    append_log('Microbenchmark LPC concluído')
            except Exception as e:append_log('Microbenchmark não executado: '+str(e))
        for index,task in enumerate(tasks):
            if CANCEL.is_set() or PAUSE.is_set():break
            if task['status']=='done':continue
            with LOCK:
                STATE['suite']['index']=index+1;STATE['tasks'][index]['status']='running'
                checkpoint()
            append_log('Preset: '+task['name'])
            try:
                completed=execute_case(task['config'],task['run_id'],suite_id,task['name'],previous)
                with LOCK:
                    STATE['tasks'][index]['status']='done' if completed else 'pending'
                    checkpoint()
            except Exception as e:
                append_log(f"Falha em {task['name']}: {e}")
                with LOCK:STATE['tasks'][index]['status']='error';STATE['tasks'][index]['error']=str(e)
        with LOCK:
            if CANCEL.is_set():
                for t in STATE['tasks']:
                    if t['status']=='pending':t['status']='cancelled'
            pending=any(t['status']!='done' for t in STATE['tasks'])
            STATE['status']=('Cancelado' if CANCEL.is_set() else 'Pausado' if PAUSE.is_set() and pending else
                             'Concluído com falhas' if any(t['status']=='error' for t in STATE['tasks']) else 'Concluído')
    except Exception as e:
        with LOCK:STATE['error']=str(e);STATE['status']='Erro'
    finally:
        with LOCK:
            STATE['running']=False;STATE['current']=None;STATE['pausing']=False
            STATE['can_resume']=any(t['status']!='done' for t in STATE['tasks'])
            checkpoint()

def resolve_suite(raw,i):
    if not isinstance(raw,dict):raise ValueError('Suite inválida')
    ids=raw.get('ids',[])
    if not isinstance(ids,list) or not ids or len(ids)>len(PRESETS) or any(x not in BY_ID for x in ids):raise ValueError('Selecione presets válidos')
    overrides=raw.get('overrides',{})
    if not isinstance(overrides,dict) or any(k not in ('seconds','warmup','repeat','seed') for k in overrides):raise ValueError('Overrides inválidos')
    tasks=[];skipped=[]
    for pid in dict.fromkeys(ids):
        p=BY_ID[pid];d={**p['config'],**overrides}
        if d['workers']>min(64,i['logical_cpus'],os.cpu_count() or 1):skipped.append(p['name']+': CPUs insuficientes');continue
        available=available_engines(i,d['profile']);not_available=[k for k in d['engines'] if k not in available];d['engines']=[k for k in d['engines'] if k in available]
        if not_available:skipped.append(p['name']+': indisponíveis '+', '.join(not_available))
        if not d['engines'] or (p.get('matched') and not_available):continue
        c=validate(d);tasks.append({'name':p['name'],'preset_id':pid,'run_id':uuid.uuid4().hex,'config':c})
    if not tasks:raise ValueError('Nenhum preset executável nesta máquina. Verifique o setup.')
    return tasks,skipped
def launch(tasks,skipped,include_micro=False,saved=None):
    with LOCK:
        if STATE['running']:return False
        sid=saved['suite']['id'] if saved else uuid.uuid4().hex
        previous=[r for r in history() if r.get('suite_id')==sid] if saved else []
        queue=[{**t,'status':'done' if t.get('status')=='done' else 'pending'} for t in tasks]
        CANCEL.clear();PAUSE.clear()
        STATE.update(running=True,status='Iniciando',current=None,progress={},results=list(reversed(previous)),
                     error='',log=list(skipped),micro=[],suite={'id':sid,'index':0,'total':len(tasks)},
                     tasks=queue,pausing=False,can_resume=False)
        checkpoint()
        threading.Thread(target=execute_queue,args=(queue,sid,include_micro,previous),daemon=True).start()
    return True

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,status=200,ctype='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
    def do_GET(self):
        p=urlparse(self.path).path
        if p=='/api/info':return self.reply(info())
        if p=='/api/state':
            with LOCK:
                return self.reply({**STATE,'can_resume':not STATE['running'] and
                                   (STATE['can_resume'] or saved_queue() is not None)})
        if p=='/api/history':return self.reply(history()[:500])
        if p=='/api/presets':return self.reply({'presets':PRESETS,'suites':SUITES})
        if p=='/api/datasets':return self.reply(sorted(x.name for x in DATA.glob('*.wav')))
        if p in ('/api/export.csv','/api/export-raw.csv'):return self.reply(csv_bytes(history(),p=='/api/export.csv'),ctype='text/csv; charset=utf-8')
        if p=='/api/export.xlsx':return self.reply(xlsx_bytes(history()),ctype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        if p=='/api/export.json':return self.reply(history())
        if p=='/api/microhistory':
            return self.reply([json.loads(x.read_text(encoding='utf-8')) for x in sorted((RESULTS/'micro').glob('*.json'))])
        names={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if p in names:
            file,ct=names[p];return self.reply((WEB/file).read_bytes(),ctype=ct)
        self.reply({'error':'Não encontrado'},404)
    def do_POST(self):
        global ACTIVE
        # browser CSRF guard: loopback-only JSON API, reject foreign Origin.
        origin=self.headers.get('Origin');host=self.headers.get('Host','')
        if origin and origin not in (f'http://{host}',):return self.reply({'error':'Origem não permitida'},403)
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply({'error':'JSON obrigatório'},415)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=65536:raise ValueError('Corpo inválido')
            raw=json.loads(self.rfile.read(length));p=urlparse(self.path).path
            if p in ('/api/start','/api/suite'):
                i=info()
                if p=='/api/start':c=validate(raw)
                if not i['build_ready']:raise ValueError('Compile e valide a engine primeiro (setup.bat)')
                if p=='/api/start':
                    unavailable=[k for k in c['engines'] if k not in available_engines(i,c['profile'])]
                    if unavailable:raise ValueError('Engines indisponíveis ou não validadas: '+', '.join(unavailable))
                    tasks=[{'name':'Manual','run_id':uuid.uuid4().hex,'config':c}];skipped=[]
                else:tasks,skipped=resolve_suite(raw,i)
                if not launch(tasks,skipped,p=='/api/suite' and raw.get('micro',True) is True):return self.reply({'error':'Já existe uma execução'},409)
                return self.reply({'ok':True,'tasks':len(tasks),'skipped':skipped})
            if p=='/api/micro':
                with LOCK:
                    if STATE['running']:raise ValueError('Pare o benchmark antes de executar o microbenchmark')
                    if not binary('simd-micro').is_file() or not info()['avx2']:raise ValueError('Microbenchmark requer build e AVX2')
                    result=json.loads(subprocess.check_output([str(binary('simd-micro'))],text=True,timeout=45))
                return self.reply(result)
            if p=='/api/cancel':
                with LOCK:
                    CANCEL.set()
                    if ACTIVE and ACTIVE.poll() is None:ACTIVE.terminate()
                return self.reply({'ok':True})
            if p=='/api/pause':
                with LOCK:
                    if not STATE['running']:return self.reply({'error':'Nenhuma execução ativa'},409)
                    PAUSE.set()
                    STATE['pausing']=True
                return self.reply({'ok':True})
            if p=='/api/resume':
                with LOCK:
                    if STATE['running']:return self.reply({'error':'Já existe uma execução'},409)
                    saved=saved_queue()
                    if saved is None:return self.reply({'error':'Nenhuma bateria pendente'},409)
                    machine=info()
                    for task in saved['tasks']:
                        if task['status']=='done':continue
                        config=validate(task['config'])
                        if not machine['build_ready'] or set(config['engines'])-set(available_engines(machine,config['profile'])):
                            raise ValueError('Recompile e valide as engines da bateria para retomar')
                    launch(saved['tasks'],saved['log'],saved=saved)
                return self.reply({'ok':True})
            return self.reply({'error':'Não encontrado'},404)
        except (ValueError,TypeError,KeyError) as e:return self.reply({'error':str(e)},400)
        except Exception as e:return self.reply({'error':str(e)},500)

def main():
    port=8765
    for candidate in range(8765,8785):
        try:server=ThreadingHTTPServer(('127.0.0.1',candidate),Handler);port=candidate;break
        except OSError:continue
    else:raise RuntimeError('Nenhuma porta local disponível')
    url=f'http://127.0.0.1:{port}';print('Luminor Transcoding Lab: '+url,flush=True)
    if '--no-browser' not in sys.argv:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        with LOCK:
            CANCEL.set()
            if ACTIVE and ACTIVE.poll() is None:ACTIVE.terminate()
        server.server_close()
if __name__=='__main__':main()
