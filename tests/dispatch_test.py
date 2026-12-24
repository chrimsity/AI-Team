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
    if "noquote" not in s: out+="\\n引用：「50000」"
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
    for goal,state in [('test','已完成'),('bad123','待核实'),('noquote','待核实'),('fail123','失败'),('hang','已取消')]:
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
        if goal=='noquote':
            assert not (folder/'notes.md').exists() and status['review']=='证据不足'
        print(goal,state)
    source='任务记录：本地脚本执行结束，模型调用次数为 0。'
    for review,expected in [
            ('通过\n引用：「模型调用次数为 0」','通过'),
            ('通过','证据不足'),
            ('通过\n没有核对原件，暂时无法确认。','证据不足'),
            ('通过\n引用：「模型调用次数为 4」','证据不足'),
            ('通过\n引用：「模型调用次数为 0」\n引用：「用户已确认」','证据不足'),
            ('通过\n引用：「0」','证据不足'),
            ('证据不足\n缺少调用记录','证据不足'),
            ('看起来没问题','需修正'),
            ('','需修正')]:
        assert a.gate(review,source)[0]==expected,review
    q.stop()
    print('scheduler and mock dispatch OK')
