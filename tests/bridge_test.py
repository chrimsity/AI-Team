import sys
import time
import json
from io import StringIO
from unittest.mock import Mock

from fixture import isolated_project


with isolated_project() as p:
    sys.path.insert(0, str(p))
    import dispatch as a, wecom_bridge as wx
    q=a.Queue()
    br=wx.Bridge(q,a.material)
    br.state='连接中'
    br.expires=time.time()+100
    br.proc=Mock()
    br.proc.stdin=StringIO()
    def msg(text,mid='a',uid='owner'):
        br.event(dict(type='cmd',uid=uid,id=mid,text=text))
    br.event(dict(type='ready'))
    assert br.state=='配对中'
    msg('AI 配对 wrong')
    assert br.state=='配对中'
    msg('AI 配对 '+br.code)
    assert br.state=='已验证'
    msg('AI 复算','b')
    assert not q.jobs
    try:br.request('enable',{'uid':'owner'})
    except ValueError:pass
    else:raise AssertionError
    (p/'inbox/sample.csv').write_text('original')
    br.request('enable',{'uid':'owner','send':True,'source':'sample.csv','metered':True})
    (p/'inbox/sample.csv').write_text('modified')
    msg('AI 复算','c','other')
    assert not q.jobs
    msg('AI 复算','d')
    msg('AI 复算','d')
    assert len(q.jobs)==1
    for i in range(40):
        if br.job('1')[0]['state']=='已完成':break
        time.sleep(.1)
    br.tick()
    assert br.notified=={'1'}
    msg('AI 报告','e')
    def last():
        return json.loads(br.proc.stdin.getvalue().strip().splitlines()[-1])['body']
    assert '未开启' in last()
    br.excerpts=True
    msg('AI 进度','f')
    assert '已完成' in last()
    msg('AI 报告','g')
    assert '24,000' in last()
    msg('AI 报告 5','h')
    assert '没有' in last()
    submit=q.submit
    q.submit=Mock(return_value='fake')
    msg('AI 分析 核对数字','i')
    code=br.pending[0]
    msg('AI 确认 '+code,'j','other')
    assert not q.submit.called
    msg('AI 确认 '+code,'k')
    assert q.submit.call_args.kwargs['selected']=='original'
    assert q.submit.call_args.args[0]['goal']=='核对数字'
    msg('AI 确认 '+code,'l')
    assert q.submit.call_count==1
    br.expires=0
    br.tick()
    assert br.state=='关闭' and br.inputs is None
    br.close()
    q.stop()
    print("Pair, isolation, duplicate, opt-in, local check, report, frozen inputs, one-use code, expiration OK")
