"""One-off foreground compatibility checks in volatile workspaces. No in-process inference."""
import datetime
from trial_env import *

REC = ROOT/'evaluation/codex'
TEMP = ROOT/'tmp/codex-takes'
OUTPUT = '.agents/skills/agent-failure-analysis/scripts/trace_tools.py'
MODEL = 'gpt-6.3-astra'
CASES = ('case-a','case-b','case-c')

def verify():
    check_frozen()
    assert SHA((REC/'FROZEN.sha256').read_bytes())=='f61821e96d822b724b3f58a7c8615069a7167d91736bd3dd2cce67cae972091e'
    for row in (REC/'FROZEN.sha256').read_text().splitlines():
        h,filename = row.split('  ')
        assert SHA((REC/filename).read_bytes())==h

def guard(cwd,env):
    # Never send the source or key paths to inference. Check denial with an empty read.
    canary=cwd.parent/'blocked'
    canary.write_text('canary')
    key=E2E/'expectations.json'
    diagnostic = """import os, sys, pathlib, subprocess
assert sys.version_info >= (3,11)
for f in sys.argv[1:]:
    try:
        with open(f, 'rb'): pass
    except PermissionError:
        continue
    raise RuntimeError('Isolation check failed')
p=pathlib.Path('work')
p.mkdir()
p.rmdir()
"""
    r=cmd(cwd,env,['sandbox','-P','afa','-C',str(cwd),'--','/bin/sh','-c',
      'python3 -I -B -c "$1" "$2" "$3" && python3 -I -B "$4" --version',
      'check',diagnostic,str(canary),str(key),OUTPUT])
    if r.returncode or '0.1.1' not in r.stdout:
        print('Canary failure',r.returncode,r.stderr[:900],r.stdout[:400],flush=True)
        raise RuntimeError('Sandbox gate failed')
    return True

def run(case, live):
    verify()
    with project(case) as (cwd,env):
        version=auth(cwd,env)
        assert version=='codex-cli 0.177.3'
        assert guard(cwd,env)
        host=Path(BASE[0]).resolve().with_name('codex-code-mode-host')
        host_check=subprocess.run([str(host),'--help'],env=env,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=8)
        assert host_check.returncode==0
        assert 'code_mode_host' in BASE and BASE[BASE.index('code_mode_host')-1]=='--enable'
        assert not any('code_mode'==arg for arg in BASE)
        catalog=json.loads(cmd(cwd,env,['debug','models','--bundled']).stdout)
        mode=next(x['tool_mode'] for x in catalog['models'] if x['slug']==MODEL)
        print('Bundled model tool mode:',mode,'native host executable present and enabled',flush=True)
        assert 'code_mode' in mode
        dry=cmd(cwd,env,['-c','model="'+MODEL+'"','debug','prompt-input','Offline validation.'])
        assert dry.returncode==0 and not any(w in dry.stderr.lower() for w in ['disabled','unavailable','cannot create','error'])
        print(case,version,'access denied to sibling and key; helper runs',flush=True)
        probe_result=probe(cwd,env,True,('--strict-config',))
        print(case,'scanner and usage',probe_result,flush=True)
        assert probe_result['installed']==[('repo',True,True)] and probe_result['skills']==1 and probe_result['errors']==0
        assert probe_result['included'] is True and probe_result['headroom'] and not probe_result['limited']
        before=tree(cwd)
        assert len(before)==9
        prompt=json.loads((REC/'prompts.json').read_bytes())[case]
        argv=BASE+['exec','--strict-config','--ignore-user-config','--ignore-rules','--skip-git-repo-check','--ephemeral','--json','--model',MODEL,'-C',str(cwd),prompt]
        if not live: return
        dest=TEMP/case
        # Exclusive creation reserves this case before launch. Never reuse an attempt.
        dest.mkdir(mode=0o700)
        receipt=dict(case=case,cli=version,zip_sha256=SHA(ZIP.read_bytes()),initial_files=before,scan=probe_result,
            prompt_sha256=SHA(prompt.encode()),model_requested=MODEL,timeout_s=480,
            started=datetime.datetime.now(datetime.timezone.utc).isoformat(),command=argv[:-2]+['<project>','<prompt>'])
        def write():
            (dest/'run.json').write_text(json.dumps(receipt,indent=2)+'\n')
        write()
        print(case,'launch',receipt['started'],flush=True)
        start=time.monotonic()
        with subprocess.Popen(argv,env=env,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
            try:
                out,err=proc.communicate(timeout=480)
            except subprocess.TimeoutExpired:
                receipt['timeout']=True
                os.killpg(proc.pid,signal.SIGKILL)
                out,err=proc.communicate(timeout=10)
        receipt.update(elapsed_s=round(time.monotonic()-start,3),exit_code=proc.returncode,
             stream_sha256=SHA(out), stderr_sha256=SHA(err))
        def scrub(data):
            return data.replace(env['HOME'].encode(),b'<cli-home>').replace(str(cwd).encode(),b'<project>').replace(str(cwd.parent).encode(),b'<trial>').replace(str(Path.home()).encode(),b'<home>')
        (dest/'events.jsonl').write_bytes(scrub(out))
        (dest/'cli.stderr').write_bytes(scrub(err))
        write()
        print(case,proc.returncode,receipt['elapsed_s'],'seconds',len(out),'event bytes',flush=True)
        assert not any(f.is_symlink() for f in cwd.rglob('*'))
        after=tree(cwd)
        receipt['unchanged']=before=={k:v for k,v in after.items() if not k.startswith('work/')}
        receipt['outputs']={k:v for k,v in after.items() if k.startswith('work/')}
        write()
        work=cwd/'work'
        if work.is_dir(): shutil.copytree(work,dest/'work')
        verify()
        assert receipt['unchanged']
        assert proc.returncode==0 and not receipt.get('timeout')
        assert (work/'report.json').is_file() and (work/'report.md').is_file(), 'Missing final outputs, stop for evaluation'
        check=subprocess.run([sys.executable,'-B',OUTPUT,'check-report','work/report.json','--snapshot','work/snapshot.json','--evidence','work/evidence.json'],cwd=cwd,env=env,capture_output=True,timeout=10)
        (dest/'recheck.json').write_bytes(check.stdout)
        print(case,'independent check',check.returncode,flush=True)
        if check.returncode==0:
            md=subprocess.run([sys.executable,'-B',OUTPUT,'render','work/report.json'],cwd=cwd,env=env,capture_output=True,timeout=10,check=True)
            print(case,'render matches',md.stdout==(work/'report.md').read_bytes(),flush=True)

if __name__=='__main__':
    if not __debug__: raise SystemExit('assertions required')
    if sys.argv[1:]==['--preflight']:
        run('case-b',False)
    elif sys.argv[1:]==['--launch']:
        TEMP.mkdir(mode=0o700,exist_ok=True)
        assert (TEMP/'case-a/run.json').is_file()
        for case in CASES[1:]:
            if not (TEMP/case).exists(): run(case,True)
    else: raise SystemExit('no mode')
