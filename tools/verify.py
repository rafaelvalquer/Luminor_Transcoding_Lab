"""Full differential bit-exact checks on every selectable codec backend."""
import argparse,pathlib,subprocess,json,os,sys,re
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from presets import VERSION

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--build-dir', type=pathlib.Path, default=root/'build')
build = parser.parse_args().build_dir.resolve()
b=build/'bin'; suffix='.exe' if os.name=='nt' else ''
MODES=['scalar','avx2-single','avx2-multi','avx2-lpc-fast','avx2-multi-fast','avx2-pitch','avx2-fixed','avx2-adaptive','avx2-combined','avx2-combined-multi','avx2-auto','avx2-soa']
def run(name,args=()):
 p=subprocess.run([str(b/(name+suffix)),*args],text=True,capture_output=True);print(name,*args,p.stdout,p.stderr,flush=True);return p
def valid(p,ref):
 m=re.search('hash=([0-9a-f]+)',p.stdout);return p.returncode==0 and bool(m and m[1]==ref)
base=run('lab-baseline',['--selftest']);ref=re.search('hash=([0-9a-f]+)',base.stdout)
if base.returncode!=0 or not ref:raise SystemExit('Baseline self-test failed')
ref=ref[1];simd=run('simd-test');engines={'baseline':'passed'};details={'baseline':base.stdout.strip(),'simd':simd.stdout.strip()}
for mode in MODES:
 if mode.startswith('avx2') and simd.returncode!=0:
  engines[mode]='no_avx2' if simd.returncode==77 else 'failed';continue
 p=run('lab-candidate',['--selftest-mode',mode]);engines[mode]='passed' if valid(p,ref) else 'failed';details[mode]=(p.stdout+p.stderr).strip()
for mode in ('o2','native','novec','lto','pgo'):
 if (b/('lab-'+mode+suffix)).is_file():
  p=run('lab-'+mode,['--selftest']);engines['baseline-'+mode]='passed' if valid(p,ref) else 'failed';details['baseline-'+mode]=(p.stdout+p.stderr).strip()
profiles={}
p=run('lab-profile',['--selftest']);profiles['baseline']='passed' if valid(p,ref) else 'failed'
for mode in MODES:
 if engines.get(mode)!='passed':continue
 p=run('lab-candidate-profile',['--selftest-mode',mode]);profiles[mode]='passed' if valid(p,ref) else 'failed'
status='passed' if all(v=='passed' for v in engines.values()) and all(v=='passed' for v in profiles.values()) else 'partial'
(build/'validation.json').write_text(json.dumps({'version':VERSION,'status':status,'engines':engines,'profiles':profiles,'details':details},indent=2),encoding='utf-8')
print('Validation:',status,engines,flush=True)
if status!='passed':print('Backends reprovados ficam bloqueados; baseline continua disponível.')
