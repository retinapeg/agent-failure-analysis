from pathlib import Path
import hashlib, os, shutil, subprocess as sp, tarfile, tempfile, json, re, sys, io
root=Path.cwd()
def invoke(cwd,*argv,expected=0):
    p=sp.run(argv,cwd=cwd,capture_output=True,timeout=150,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1','UV_OFFLINE':'1','UV_PYTHON_DOWNLOADS':'never'})
    if p.returncode!=expected:
        print('unexpected exit',p.returncode,argv,p.stdout.decode()[-2400:],p.stderr.decode()[:750],flush=True)
        raise SystemExit(1)
    return p.stdout
commit=invoke(root,'git','rev-parse','HEAD').strip().decode()
payload=invoke(root,'git','archive','--format=tar',commit)
print('Clean export',commit,len(payload),'bytes',flush=True)
for version in sys.argv[1:]:
  with tempfile.TemporaryDirectory(prefix='afa-release-test-') as d:
    cwd=Path(d)/'source'
    cwd.mkdir()
    with tarfile.open(mode='r',fileobj=io.BytesIO(payload)) as f:
        f.extractall(cwd,filter='data')
    assert not any((cwd/x).exists() for x in ['dist','tmp','.venv','.git'])
    invoke(cwd,'uv','--offline','venv','--python',version,'.venv')
    py=cwd/'.venv/bin/python'
    invoke(cwd,'uv','--offline','pip','install','--python',py,'pytest==9.2.0')
    print('Runtime',invoke(cwd,py,'--version').decode().strip(),invoke(cwd,py,'-I','-m','pytest','--version').decode().strip(),flush=True)
    for name in ('dist','repeat'):
        dest=cwd/name
        invoke(cwd,py,'-I','scripts/build_release.py','--out',name)
        checks=invoke(dest,'shasum','-a','256','-c','SHA256SUMS')
        assert checks.count(b': OK')==5
        assert {p.name:p.read_bytes() for p in dest.iterdir()}=={p.name:p.read_bytes() for p in (root/'dist').iterdir()}
    print('Two byte-identical builds + five checksums each',flush=True)
    z=next((cwd/'dist').glob('*.zip'))
    for host in ('.agents','.claude'):
        project=Path(d)/('test-'+host[1:])
        project.mkdir()
        lib=project/host/'skills'
        invoke(project,'mkdir','-p',lib)
        invoke(project,'unzip','-n',z,'-d',lib)
        m=invoke(lib,'shasum','-a','256','-c','agent-failure-analysis/MANIFEST.txt')
        assert m.count(b': OK')==7
        tool=lib/'agent-failure-analysis/scripts/trace_tools.py'
        assert b'trace_tools 0.1.1' in invoke(project,py,'-I',tool,'--version')
        for src in sorted((cwd/'examples').glob('*/bundle.json')):
            work=project/src.parent.name
            invoke(project,py,'-I',tool,'prepare',src,'--out',work)
            for child in ['evidence.json','snapshot.sha256']:
                if child=='snapshot.sha256':
                    assert (work/child).read_bytes()==(src.parent/child).read_bytes()
                else:
                    packet=json.loads((src.parent/child).read_bytes())
                    packet['skill_version']='0.1.1'
                    assert json.loads((work/child).read_bytes())==packet
            assert (work/'snapshot.json').read_bytes()==src.read_bytes()
            invoke(work,'shasum','-a','256','-c','snapshot.sha256')
            report=src.parent/'report.json'
            checked=json.loads(invoke(project,py,'-I',tool,'check-report',report,'--snapshot',work/'snapshot.json','--evidence',work/'evidence.json'))
            assert checked['ok'] and not checked['errors'] and not checked['warnings']
            invoke(project,py,'-I',tool,'render',report,'-o',work/'report.md')
            assert (work/'report.md').read_bytes()==(src.parent/'report.md').read_bytes()
        print(host,'manifest, validate/prepare, check, render 5/5',flush=True)
    reference=(cwd/'evaluation/release-check.json').read_bytes()
    assert invoke(cwd,py,'-I','evaluation/verify_release.py')==reference
    assert invoke(cwd,py,'-I','evaluation/verify_release.py','--require-all-cases',expected=1)==reference
    print('Exact JSON replay, normal 0, strict 1 (A infrastructure, C partial-only)',flush=True)
    print(invoke(cwd,py,'-I','-m','pytest','-q').decode().strip().splitlines()[-1],flush=True)
