"""One dedicated WeCom bot session. No credentials or chat transcripts on disk."""
import json
import re
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path

ACTIVE = ('排队中','进行中')
TRANSPORT=Path(__file__).resolve().parent/'.board/wecom/transport.cjs'


def short(text):
    body=text.encode('utf8')
    return text if len(body)<=1800 else body[:1750].decode('utf8','ignore')+'…（节选）'


class Bridge:
    def __init__(self,queue,material):
        self.queue=queue
        self.material=material
        self.lock=threading.RLock()
        self.quit=threading.Event()
        self.proc=None
        self.reset()

    def reset(self,note='未连接。'):
        old,self.proc=self.proc,None
        if old:
            try:
                old.stdin.close()
                old.wait(timeout=1)
            except (OSError,subprocess.TimeoutExpired):
                old.kill()
                old.wait()
        self.state='关闭'
        self.uid=self.code=self.source=''
        self.pending=None
        self.inputs=None
        self.excerpts=False
        self.seen=set()
        self.owned={}
        self.notified=set()
        self.last=''
        self.note=note
        self.count=0
        self.expires=0
        self.connected=False
        self.lost=0

    def status(self):
        return dict(state=self.state,uid=self.uid,code=self.code,note=self.note,
                    source=self.source,excerpts=self.excerpts,last=self.last,count=self.count,
                    online=self.connected,left=max(0,int(self.expires-time.time())))

    def write(self,data):
        self.proc.stdin.write(json.dumps(data,ensure_ascii=False)+'\n')
        self.proc.stdin.flush()

    def request(self,action,data):
        with self.lock:
            if action=='prepare':
                if self.state!='关闭':
                    raise ValueError('已有连接，请先断开。')
                bot=data.get('bot')
                secret=data.get('secret')
                if not all(isinstance(x,str) and 1<=len(x)<=512 and not re.search(r'\s',x) for x in (bot,secret)):
                    raise ValueError('请填写长连接机器人的 Bot ID 和 Secret。')
                if data.get('read') is not True:
                    raise ValueError('请确认使用专用的长连接机器人。')
                node=shutil.which('node')
                if not node:
                    raise ValueError('请安装 Node.js 18 或更新版本。')
                self.reset('正在连接企业微信官方服务。')
                self.state='连接中'
                self.expires=time.time()+35
                try:
                    self.proc=subprocess.Popen([node,str(TRANSPORT)],stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8',
                        cwd=TRANSPORT.parent,bufsize=1)
                    self.write(dict(type='init',id=bot,secret=secret))
                    threading.Thread(target=self.consume,args=(self.proc,),daemon=True).start()
                except OSError:
                    self.reset('启动失败，请检查 Node.js。')
            elif action=='enable':
                if self.state!='已验证' or not self.connected or time.time()>=self.expires or data.get('uid')!=self.uid:
                    raise ValueError('请核对配对账号与连接状态。')
                if data.get('send') is not True:
                    raise ValueError('请确认接收人和允许回传的内容。')
                source=data.get('source','')
                if source:
                    if data.get('metered') is not True:
                        raise ValueError('业务分析需要授权使用所选材料及模型额度。')
                    self.inputs=self.material('inbox',source)
                    self.source=source
                self.excerpts=data.get('excerpts') is True
                self.state='在线'
                self.expires=time.time()+8*3600
                self.note='已启用，仅响应绑定账号的单聊指令。'
            elif action=='stop':
                self.reset('已断开。已提交的任务仍可在工作台查看或取消。')
            elif action!='status':
                raise ValueError('未知操作。')
            return self.status()

    def consume(self,proc):
        try:
            for line in proc.stdout:
                event=json.loads(line)
                with self.lock:
                    if self.proc is not proc:
                        return
                    self.event(event)
        except (ValueError,OSError,TypeError):
            pass
        finally:
            with self.lock:
                if self.proc is proc:
                    self.reset('连接已结束。请核对机器人模式、凭据和网络。')

    def event(self,event):
        kind=event.get('type')
        if time.time()>=self.expires or self.quit.is_set():
            return
        if kind=='ready':
            self.connected=True
            self.lost=0
            if self.state=='连接中':
                self.state='配对中'
                self.code=secrets.token_hex(5).upper()
                self.expires=time.time()+300
            self.note='已连接，请按页面提示操作。'
        if kind in ('taken','error'):
            self.reset('机器人已在其他地方登录。' if kind=='taken' else '认证失败或重连次数用尽。')
        if kind=='lost':
            self.connected=False
            self.lost=self.lost or time.time()
            self.note='正在等待重连。'
        if kind=='failed':
            self.note='消息未确认送达，请查看本机任务记录。'
        if kind=='sent':
            self.note='最近一次回传已获接口确认。'
        if kind!='cmd' or not self.connected:
            return
        uid,text,mid=event.get('uid'),event.get('text'),event.get('id')
        if not all(isinstance(v,str) and v for v in (uid,text,mid)) or mid in self.seen:
            return
        if self.state=='配对中' and text=='AI 配对 '+self.code:
            self.seen.add(mid)
            self.uid=uid
            self.state='已验证'
            self.code=''
            self.expires=time.time()+300
            self.note='已核对发送账号，请在本机确认授权范围。'
        elif self.state=='在线' and uid==self.uid:
            if len(self.seen)>=1000:
                self.reset('本次会话已达消息上限，请重新配对。')
                return
            self.seen.add(mid)
            self.last=time.strftime('%H:%M:%S')
            response=self.handle(text)
            if response:
                self.send(response,mid)

    def send(self,body,reply=None):
        if self.state!='在线' or not self.connected or self.quit.is_set() or time.time()>=self.expires:
            return
        self.write(dict(type='send',uid=self.uid,reply=reply,body=short('【AI Team】'+body)))

    def job(self,number):
        key=self.owned.get(number)
        with self.queue.cv:
            j=self.queue.jobs[key]
            return j['status'].copy(),j['dir']

    def record(self,payload):
        if len(self.owned)>=20:
            return '本次配对任务数已达上限，请在 Mac 重新配对。'
        try:
            key=self.queue.submit(payload,selected=self.inputs if payload['mode']=='codex' else None)
        except (ValueError,OSError):
            return '提交失败，请在 Mac 检查队列和配置。'
        num=str(len(self.owned)+1)
        self.owned[num]=key
        if payload['mode']=='codex':
            self.count+=1
        return '任务 '+num+' 已提交。查询请发送 AI 进度 '+num

    def handle(self,text):
        if text=='AI 帮助':
            return 'AI 复算、AI 进度、AI 报告。可在进度和报告后加任务编号。'+('业务派单请发送 AI 分析 加目标。' if self.source else '')
        if text=='AI 复算':
            return self.record(dict(mode='check'))
        if text.startswith('AI 分析 '):
            if not self.source or self.count>=3:
                return '本次配对未开放业务分析或已达上限。'
            goal=text[len('AI 分析 '):].strip()
            if not 1<=len(goal)<=600:
                return '请输入 1 至 600 字的目标。'
            code=secrets.token_hex(3).upper()
            self.pending=(code,time.time()+300,goal)
            return '将用 Mac 预选的材料分析，最多调用 4 次 Codex。五分钟内发送 AI 确认 '+code+' 执行。'
        if text.startswith('AI 确认 '):
            if not self.pending or time.time()>self.pending[1] or text!='AI 确认 '+self.pending[0]:
                return '确认码无效或已过期。'
            goal=self.pending[2]
            self.pending=None
            return self.record(dict(mode='codex',goal=goal,source=self.source,approved=True))
        match=re.fullmatch(r'AI (进度|报告)(?: ([1-9][0-9]?))?',text)
        if not match:
            return
        num=match[2] or str(len(self.owned))
        if num not in self.owned:
            return '本次配对中没有这项任务。'
        status,directory=self.job(num)
        summary='任务 '+num+' · '+status['state']+' · '+status['review']
        if match[1]=='进度':
            stages=[k for k in ('研究员','执行员','审核员','知识管理员') if status['stage'].startswith(k)]
            return summary+(' · '+stages[0]+'处理中' if status['state']=='进行中' and stages else '')
        if not self.excerpts:
            return summary+'。未开启报告节选回传。'
        if status['state']!='已完成' or status['review'] not in ('通过','自检'):
            return summary+'。暂不回传。'
        f=directory/'report.md'
        if directory.is_symlink() or f.is_symlink() or not f.is_file():
            return summary+'。请在 Mac 查看报告。'
        with f.open(encoding='utf8',errors='replace') as stream:
            part=stream.read(421)
        return summary+'\n报告节选\n'+part[:420]+('…' if len(part)>420 else '')

    def tick(self):
        with self.lock:
            if self.state=='关闭':
                return
            if time.time()>=self.expires or (self.lost and time.time()-self.lost>90):
                self.reset('连接超时，请核对长连接配置。' if self.state=='连接中' else '已超时，请重新配对。')
                return
            if self.state=='在线' and self.connected:
                for num in self.owned:
                    if num not in self.notified:
                        status,_=self.job(num)
                        if status['state'] not in ACTIVE:
                            self.notified.add(num)
                            self.send('任务 '+num+' · '+status['state']+' · '+status['review'])

    def run(self):
        while not self.quit.wait(2):
            try:
                self.tick()
            except OSError:
                with self.lock:
                    self.reset('企业微信连接已中断。')

    def close(self):
        self.quit.set()
        with self.lock:
            self.reset()
