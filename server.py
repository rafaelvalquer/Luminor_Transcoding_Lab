"""Local-only benchmark controller. Python 3.10+, standard library only."""
import csv, datetime as dt, io, json, os, pathlib, platform, re, subprocess, sys, threading, time, uuid, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from presets import VERSION,PRESETS,BY_ID,SUITES,CORE
from export_results import csv_bytes,xlsx_bytes
ROOT=pathlib.Path(__file__).resolve().parent; WEB=ROOT/'web'; RESULTS=ROOT/'results'; RESULTS.mkdir(exist_ok=True); DATA=ROOT/'datasets'; DATA.mkdir(exist_ok=True)
BIN=ROOT/'build'/'bin'; SUFFIX='.exe' if os.name=='nt' else ''
BACKENDS={'baseline':'lab-baseline',**{k:'lab-candidate' for k in CORE if k!='baseline'},**{'baseline-'+k:'lab-'+k for k in ('o2','native','novec','lto','pgo')}}
LOCK=threading.RLock(); STATE={'running':False,'status':'Pronto','progress':{},'current':None,'results':[],'error':'','log':[],'suite':None,'tasks':[],'micro':[]}; ACTIVE=None; CANCEL=threading.Event()
def binary(name): return BIN/(name+SUFFIX)
def info():
    try: d=json.loads(subprocess.check_output([str(binary('lab-baseline')),'--info'],text=True,timeout=5))
    except Exception as e: d={'avx2':False,'logical_cpus':os.cpu_count() or 1,'error':str(e)}
    d.update({'os':platform.platform(),'cpu':os.environ.get('PROCESSOR_IDENTIFIER') or platform.processor() or platform.machine(),'build_ready':all(binary(n).is_file() for n in ('lab-baseline','lab-candidate','lab-profile','lab-candidate-profile')) and read_validation().get('version')==VERSION,'codec':'bcg729 1.1.1 / G.729 Annex A (VAD off)','baseline_scope':'codec-level proxy, not full RTPEngine','validation':read_validation()})
    d['version']=VERSION;d['engines']=available_engines(d);d['profiles']=available_engines(d,True)
    return d
def read_validation():
    p=ROOT/'build'/'validation.json'
    try:return json.loads(p.read_text(encoding='utf-8'))
    except Exception:return {'status':'not_run'}
def available_engines(i,profile=False):
    validation=i.get('validation',{}); statuses=validation.get('profiles' if profile else 'engines',{})
    return [k for k,v in BACKENDS.items() if statuses.get(k)=='passed' and (not k.startswith('avx2') or i.get('avx2')) and (not profile or k in CORE) and binary('lab-profile' if profile and k=='baseline' else 'lab-candidate-profile' if profile else v).is_file()]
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
    if d['audio']=='wav':
        name=raw.get('wav','')
        if not isinstance(name,str) or pathlib.Path(name).name!=name or not name.lower().endswith('.wav') or not (DATA/name).is_file():raise ValueError('WAV não encontrado em datasets/')
        d['wav']=name
    engines=raw.get('engines',['baseline','avx2-single','avx2-multi'])
    if not isinstance(engines,list) or not engines or len(engines)>len(BACKENDS) or any(x not in BACKENDS for x in engines):raise ValueError('Selecione engines válidas')
    d['engines']=list(dict.fromkeys(engines)); d['profile']=bool(raw.get('profile',False)); d['sweep']=bool(raw.get('sweep',False)); d['max_calls']=raw.get('max_calls',d['calls'])
    if not isinstance(d['max_calls'],int) or not d['calls']<=d['max_calls']<=20000:raise ValueError('Limite de chamadas inválido')
    if d['sweep'] and (d['mode']!='realtime' or d['profile']):raise ValueError('Busca de capacidade exige tempo real sem profiling')
    if d['profile'] and any(k not in CORE for k in d['engines']):raise ValueError('Profiling disponível apenas nas engines principais')
    return d
def append_log(s):
    with LOCK: STATE['log']=(STATE['log']+[str(s)[-1000:]])[-30:]
def save_result(r):
    path=RESULTS/(r['id']+'.json'); tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def history():
    records=[]
    for p in sorted(RESULTS.glob('*.json'),key=lambda x:x.stat().st_mtime,reverse=True):
        try:records.append(json.loads(p.read_text(encoding='utf-8')))
        except Exception:pass
    return records
def run_one(c,engine,calls,rep,run_id,suite_id,preset_name):
    global ACTIVE
    exe=binary('lab-profile' if c['profile'] and engine=='baseline' else 'lab-candidate-profile' if c['profile'] else BACKENDS[engine]);backend='baseline' if engine.startswith('baseline') else engine;args=[str(exe),'--backend',backend,'--calls',str(calls)]
    for k in ('workers','seconds','warmup','ptime','batch','seed','mode','law','traffic','audio','direction'):args+=['--'+k,str(c[k])]
    args+=['--affinity','1' if c['affinity'] else '0']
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
        result.pop('type',None);r={'id':uuid.uuid4().hex,'run_id':run_id,'timestamp':dt.datetime.now(dt.timezone.utc).isoformat(),'version':VERSION,'suite_id':suite_id,'preset_name':preset_name,'engine':engine,'calls':calls,'repeat':rep,'clock_before':clock_before,'clock_after':clock_snapshot(),'config':{k:v for k,v in c.items() if k!='engines'},'machine':info(),'metrics':result}
        # sustainable = measured deadlines and <85% worker budget; no external network claim
        r['sustainable']=not c['profile'] and c['mode']=='realtime' and result['missing']==0 and result['late']==0 and result['cpu_percent_workers']<=85 and all(w['cpu_percent']<=85 and (not c['affinity'] or w.get('pinned')) for w in result['workers'])
        save_result(r)
        with LOCK:STATE['results'].append(r)
        return r
    finally:
        with LOCK:ACTIVE=None

def execute_case(c,run_id,suite_id,preset_name):
    for rep in range(1,c['repeat']+1):
        # rotate order to reduce systematic thermal bias
        engines=c['engines'][((rep-1)%len(c['engines'])):]+c['engines'][:((rep-1)%len(c['engines']))]
        for engine in engines:
            if CANCEL.is_set():break
            if not c['sweep']:run_one(c,engine,c['calls'],rep,run_id,suite_id,preset_name);continue
            low=0; high=None;n=c['calls']
            while not CANCEL.is_set():
                r=run_one(c,engine,n,rep,run_id,suite_id,preset_name)
                if not r:break
                if r['sustainable']:
                    low=n
                    if n>=c['max_calls']:break
                else:high=n
                if high is not None:
                    if high-low<=max(1,low//20) or high<=c['workers'] and low==0:break
                    n=max(c['workers'],(low+high)//2)
                else:n=min(c['max_calls'],max(n+1,int(n*1.5)))
            append_log(f'{engine}: maior carga aprovada nesta busca = {low} chamadas (não extrapolado)')
def execute_queue(tasks,suite_id,include_micro=False):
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
            if CANCEL.is_set():break
            with LOCK:
                STATE['suite']['index']=index+1;STATE['tasks'][index]['status']='running'
            append_log('Preset: '+task['name'])
            try:
                execute_case(task['config'],task['run_id'],suite_id,task['name'])
                with LOCK:STATE['tasks'][index]['status']='cancelled' if CANCEL.is_set() else 'done'
            except Exception as e:
                append_log(f"Falha em {task['name']}: {e}")
                with LOCK:STATE['tasks'][index]['status']='error';STATE['tasks'][index]['error']=str(e)
        with LOCK:
            if CANCEL.is_set():
                for t in STATE['tasks']:
                    if t['status']=='pending':t['status']='cancelled'
            STATE['status']='Cancelado' if CANCEL.is_set() else 'Concluído com falhas' if any(t['status']=='error' for t in STATE['tasks']) else 'Concluído'
    except Exception as e:
        with LOCK:STATE['error']=str(e);STATE['status']='Erro'
    finally:
        with LOCK:STATE['running']=False;STATE['current']=None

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
        if not d['engines']:continue
        c=validate(d);tasks.append({'name':p['name'],'preset_id':pid,'run_id':uuid.uuid4().hex,'config':c})
    if not tasks:raise ValueError('Nenhum preset executável nesta máquina. Verifique o setup.')
    return tasks,skipped
def launch(tasks,skipped,include_micro=False):
    with LOCK:
        if STATE['running']:return False
        sid=uuid.uuid4().hex;CANCEL.clear();STATE.update(running=True,status='Iniciando',current=None,progress={},results=[],error='',log=list(skipped),micro=[],suite={'id':sid,'index':0,'total':len(tasks)},tasks=[{'name':t['name'],'run_id':t['run_id'],'status':'pending','config':t['config']} for t in tasks])
        threading.Thread(target=execute_queue,args=(tasks,sid,include_micro),daemon=True).start()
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
            with LOCK:return self.reply(STATE)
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
