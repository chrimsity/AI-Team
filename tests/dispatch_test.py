import sys
import time

from fixture import isolated_project


with isolated_project() as p:
    sys.path.insert(0, str(p))
    import dispatch as a
    (p/'inbox/source.csv').write_text("sales\n50000")
    (p/'inbox/secret.txt').symlink_to(p/'README.md')
    (p/'inbox/wrong.txt').write_bytes(b'abc\x00')
    (p/'inbox/big.md').write_text('a'*66000)
    assert a.options('inbox')==['source.csv','wrong.txt']
    folder=p/'runs/crash'
    folder.mkdir()
    (folder/'status.json').write_text('{"state":"进行中","dispatch":1}')
    fake=p/'fake-cli'
    fake.write_text('''#!/usr/bin/env python3
import sys,time
from pathlib import Path
args=sys.argv
assert args[1]=="exec" and args[-1]=="-" and args[args.index("--sandbox")+1]=="read-only" and "--no-subagents" in args
s=sys.stdin.read()
if "hang" in s: time.sleep(20)
if "fail123" in s: sys.exit(1)
if "50000" not in s and not s.startswith("你是知识管理员"):sys.exit(2)
if s.startswith("你是审核员"):
    assert "待审核草稿" in s
    out="需修正" if "bad123" in s else "通过"
    out+="\\n审核证据"
else:
    out="角色回复"+s[2:5]
Path(args[args.index("--output-last-message")+1]).write_text(out)
''')
    fake.chmod(0o700)
    a.BIN=str(fake)
    q=a.Queue()
    assert '已中断' in (folder/'status.json').read_text()
    def wait(key,state):
        for i in range(250):
            if q.jobs[key]['status']['state']==state:return
            time.sleep(.03)
        raise AssertionError(q.jobs[key]['status'])
    base=dict(mode='codex',goal='test',source='source.csv',method='证据核查.md',approved=True)
    for fields in [dict(approved=False),dict(source='../README.md'),dict(method='secret.txt'),dict(source='secret.txt'),dict(source='wrong.txt'),dict(delay=-1)]:
        try:q.submit(dict(base,**fields))
        except ValueError:pass
        else:raise AssertionError(fields)
    late=q.submit(dict(mode='check', delay=1))
    demo=q.submit(dict(mode='check'))
    wait(demo,'已完成')
    assert q.jobs[demo]['status']['review']=='自检'
    assert q.jobs[late]['status']['state']=='排队中'
    q.cancel(late)
    wait(late,'已取消')
    for goal,state in [('test','已完成'),('bad123','待核实'),('fail123','失败'),('hang','已取消')]:
        key=q.submit(dict(base,goal=goal))
        if goal=='hang':
            wait(key,'进行中')
            time.sleep(.2)
            q.cancel(key)
        wait(key,state)
        folder=p/'runs'/key
        status=q.jobs[key]['status']
        if goal=='test':
            assert len(status['roles'])==4 and status['review']=='通过' and (folder/'notes.md').exists()
        if goal=='bad123':
            assert not (folder/'notes.md').exists() and status['review']=='需修正'
        print(goal,state)
    q.stop()
    print('scheduler and mock dispatch OK')
