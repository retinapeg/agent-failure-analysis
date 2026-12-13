import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile, signal, time
from pathlib import Path
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT/'dist/agent-failure-analysis-0.1.1.zip'
E2E = ROOT/'evaluation/e2e'
FROZEN = '0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a'
SHA = lambda b: hashlib.sha256(b).hexdigest()
PATH = '/opt/homebrew/opt/python@3.13/libexec/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin'
BASE = ['/opt/homebrew/bin/codex','--no-daemon']
CONF = [
    'forced_login_method="chatgpt"', 'model_provider="openai"','cli_auth_credentials_store="file"',
    'default_permissions="afa"',
    'permissions.afa.filesystem={":workspace_roots"="write",":minimal"="read","/opt/homebrew"="read"}',
    'permissions.afa.network.enabled=false','approval_policy="never"','web_search="disabled"',
    'project_doc_max_bytes=0', 'skills.bundled.enabled=false','suppress_unstable_features_warning=true',
    'shell_environment_policy.inherit="none"', 'shell_environment_policy.set={PATH="'+PATH+'",PYTHONDONTWRITEBYTECODE="1"}',
]
for setting in CONF: BASE.extend(['-c',setting])
for feature in ('memories','plugins','hooks','multi_agent','multi_agent_v2','browser_use','computer_use','apps','image_generation'):
    BASE.extend(['--disable',feature])
BASE.extend(['--enable','code_mode_host'])
def check_frozen():
    assert SHA(ZIP.read_bytes())==FROZEN
    for l in (E2E/'FROZEN.sha256').read_text().splitlines():
        if l and not l.startswith('#'):
            digest,filename=l.split('  ')
            assert SHA((E2E/filename).read_bytes())==digest
def tree(p):
    return {str(f.relative_to(p)):SHA(f.read_bytes()) for f in sorted(p.rglob('*')) if f.is_file()}
@contextmanager
def project(case):
    check_frozen()
    with tempfile.TemporaryDirectory(prefix='afa-run-') as d, tempfile.TemporaryDirectory(dir=Path.home()/'.cache',prefix='afa-test-') as h:
        tmp=Path(d).resolve()
        home=Path(h).resolve()
        app=home/'.codex'
        app.mkdir(parents=True,mode=0o700)
        # The first-party CLI retains control of authentication. No credential is copied or read.
        for name in ('auth.json','auth.lock'):
            (app/name).symlink_to(Path.home()/'.codex'/name)
        cwd=tmp/'project'
        cwd.mkdir()
        env={k:v for k,v in os.environ.items() if k in ('USER','LOGNAME','LANG')}
        env.update(HOME=str(home), CODEX_HOME=str(app), TMPDIR=str(tmp), PATH=PATH, LANG='en_US.UTF-8')
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(cwd/'.agents/skills')
        shutil.copytree(E2E/'inputs'/case,cwd/'input')
        assert len(tree(cwd))==9
        yield cwd,env
def cmd(cwd,env,argv,timeout=25):
    return subprocess.run(BASE+argv,env=env,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,text=True)
def auth(cwd,env):
    a=cmd(cwd,env,['login','status'])
    if a.returncode!=0 or 'Logged in using ChatGPT' not in (a.stdout+'\n'+a.stderr).splitlines():
        raise RuntimeError('No ChatGPT auth confirmed')
    v=cmd(cwd,env,['--version'])
    assert v.returncode==0
    return v.stdout.strip()
def probe(cwd,env,usage=False,additional=()):
    with subprocess.Popen(BASE+list(additional)+['app-server','--stdio'],cwd=cwd,env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        def send(obj):
            proc.stdin.write(json.dumps(obj)+'\n')
            proc.stdin.flush()
        def reply(i):
            for line in proc.stdout:
                o=json.loads(line)
                if o.get('id')==i:
                    if 'error' in o:
                        raise RuntimeError('CLI included usage read failed: code '+str(o['error'].get('code')))
                    return o['result']
            raise RuntimeError('CLI ended before quota read')
        try:
            def expired(signum,frame): raise TimeoutError('Usage preflight timed out')
            old=signal.signal(signal.SIGALRM,expired)
            signal.alarm(25)
            send({'method':'initialize','id':1,'params':{'clientInfo':{'name':'afa_check','version':'0.1.1'}}})
            reply(1)
            send({'method':'initialized','params':{}})
            send({'method':'skills/list','id':3,'params':{'cwds':[str(cwd)],'forceReload':True}})
            entry=reply(3)['data'][0]
            matches=[s for s in entry['skills'] if s['name']=='agent-failure-analysis']
            details={'installed':[(s['scope'],s['enabled'],Path(s['path'])==cwd/'.agents/skills/agent-failure-analysis/SKILL.md') for s in matches], 'errors':len(entry['errors']),'skills':len(entry['skills'])}
            if not usage: return details
            send({'method':'account/rateLimits/read','id':2,'params':{'excludeResetCreditDetails':True,'supportsLunaReserve':False}})
            q=reply(2)
            limits=q.get('rateLimits') or {}
            windows=[limits[x]['usedPercent'] for x in ('primary','secondary') if limits.get(x)]
            return {**details,'included':q.get('ordinaryUsageAllowed'),'available_windows':len(windows),'headroom':bool(windows and max(windows)<85),'limited':bool(limits.get('rateLimitReachedType') or limits.get('spendControlReached'))}
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM,old)
            proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill()
if __name__=='__main__':
    with project('case-a') as (cwd,env):
        print(auth(cwd,env),'ChatGPT',flush=True)
        if 'quota' in sys.argv: print(probe(cwd,env,True),flush=True)
        if 'discovery' in sys.argv:
            d=cmd(cwd,env,['debug','prompt-input','Analyse the recorded agent run.'])
            print('preflight result',d.returncode,'skill present', 'agent-failure-analysis' in d.stdout, 'source mentioned', str(ROOT) in d.stdout,'key mentioned','expectations.json' in d.stdout)
            if d.returncode: print(d.stderr[:550])
