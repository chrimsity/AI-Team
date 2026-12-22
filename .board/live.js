(()=>{
 let version=-1, running=false, history=[], selected=null, online=false, notify=false, expanded=false;
 const active=j=>['排队中','进行中'].includes(j.state);
 const api=async (path,data={})=>{
   const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12000);
   try{
     const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Team':'local'},body:JSON.stringify(data),signal:controller.signal});
     const json=await res.json();if(!res.ok)throw Error(json.error||'连接失败，请检查终端地址。');return json
   }finally{clearTimeout(timeout)}
 };
 $('compose').textContent='＋　新建任务';
 $('how').textContent='运行说明 ↗';
 $('how').onclick=$('time').onclick=()=>modal('本机调度中心','<p>任务按可执行时间逐个运行。网页约每两秒刷新一次。关闭标签页后，本机服务仍会继续执行。</p><p>要接收浏览器通知，请保持此页打开并允许通知。终端关闭或电脑关机会中断服务，未完成的任务不会自动重试。</p><p>停止运行请在调度中心终端按 Control+C。请勿分享当前地址或含业务数据的工作台副本。</p>');
 const jobHtml=j=>'<div class="job"><div class="space"><button data-show="'+e(j.id)+'" class="ref">'+e(j.title)+'</button><div class="row"><span class="tag '+(j.type==='业务'?'biz':'')+'">'+e(j.type)+'</span><b>'+e(j.state)+'</b>'+(active(j)?'<button class="cancel" data-cancel="'+e(j.id)+'">取消</button>':'')+'</div></div><small>'+e(j.stage)+'</small><details data-trace="'+e(j.id)+'"><summary>执行记录 · '+j.events.length+'</summary>'+j.events.map(([t,s])=>'<div class="trace">'+e(t)+'　'+e(s)+'</div>').join('')+'</details></div>';
 function panel(problem=''){
   const tasks=history.filter(active),done=history.filter(j=>!active(j)).reverse();
   const queue=tasks.sort((a,b)=>(a.state==='进行中'?0:1)-(b.state==='进行中'?0:1));
   const opened=new Set([...$('live').querySelectorAll('details[open]')].map(x=>x.dataset.trace));
   $('live').innerHTML='<div class="space bar"><div class="row"><i class="dot '+(online?'':'red')+'"></i><b>'+(online?'调度中心在线':'调度中心已断开')+'</b><small>'+tasks.filter(j=>j.state==='进行中').length+' 运行中　'+tasks.filter(j=>j.state==='排队中').length+' 排队中</small></div><div class="row"><button class="ref" id="wecom">'+wxLabel()+'</button><button class="ref" id="reload">刷新资料</button><button class="ref" id="notify">'+(notify?'关闭桌面通知':'开启桌面通知')+'</button></div></div>'+(problem?'<div class="msg">'+e(problem)+'</div>':'')+queue.map(jobHtml).join('')+done.slice(0,expanded?done.length:1).map(jobHtml).join('')+(done.length>1?'<button class="ref" id="more" style="margin-top:12px">'+(expanded?'收起记录':'本次会话的全部记录（'+done.length+'）')+'</button>':'');
   $('live').querySelectorAll('details').forEach(el=>el.open=opened.has(el.dataset.trace));
   $('compose').disabled=!online;
 }
 function report(j){
   const text='任务'+j.state+' · '+j.title;
   toast(text);
   if(notify&&window.Notification&&Notification.permission==='granted'){
     try{const n=new Notification('AI Team · 任务'+j.state,{body:'打开工作台查看结果。'});n.onclick=()=>{window.focus();openResult(j.id)}}catch{notify=false;toast('桌面通知不可用，结果已记录在工作台。')}
   }
 }
 function openResult(id){
   const idx=D.tasks.findIndex(t=>t.id===id);
   if(idx>=0){go(0,'全部',idx);if(!D.tasks[idx].docs.report){tab='task';paint()}}
 }
 async function poll(){
   if(running)return;
   running=true;
   try{
     const data=await api('poll',{revision:version});
     if(version===data.revision&&online&&!selected)return;
     online=true;
     const old=new Map(history.map(j=>[j.id,j]));
     const current=D.tasks[selection]?.id;
     if(data.board)Object.assign(D,data.board);
     history=data.jobs;
     if(mode===0 && tab==='task' && old.has(current) && active(old.get(current)) && history.some(j=>j.id===current&&!active(j))){
       const item=D.tasks.find(t=>t.id===current);
       if(item?.docs.report)tab=item.state==='待核实'&&item.docs.review?'review':'report'
     }
     if(version>=0)history.filter(j=>!active(j)&&(!old.has(j.id)||active(old.get(j.id)))).forEach(report);
     version=data.revision;
     if(mode===0&&current){selection=D.tasks.findIndex(t=>t.id===current);if(selection<0)selection=0}
     drawStats();paint();panel(data.problem);
     if(selected&&D.tasks.some(t=>t.id===selected)){openResult(selected);selected=null}
     $('time').textContent='本机工作台 · 更新于 '+D.stamp+'　运行说明 ↗';
   }catch(err){
     if(online||version===-1){online=false;panel('无法读取本机进度。请检查服务终端，重启后使用新地址。')}
   }finally{running=false}
 }
 $('live').onclick=async ev=>{
   const b=ev.target.closest('button');if(!b)return;
   try{
     if(b.dataset.show)openResult(b.dataset.show);
     if(b.id==='wecom')await loadWX(true);
     if(b.id==='reload'){await api('refresh');await poll();toast('已请求更新资料')}
     if(b.id==='more'){expanded=!expanded;panel()}
     if(b.dataset.cancel&&confirm('确定取消该任务？已完成的步骤会保留。')){await api('cancel',{key:b.dataset.cancel});await poll()}
     if(b.id==='notify'){
       if(notify)notify=false;
       else if(!('Notification'in window))toast('浏览器不支持桌面通知，请查看页内消息。');
       else {notify=(await Notification.requestPermission())==='granted';if(!notify)toast('未获得通知权限，将保留页内消息。')}
       panel()
     }
   }catch(err){toast(err.message)}
 };
 $('compose').onclick=async()=>{
   let opts;
   try{opts=await api('options')}catch{toast('暂时无法读取可用资料，请检查终端。');return}
   const options=list=>list.map(x=>'<option value="'+e(x)+'">'+e(x)+'</option>').join('');
   modal('新建任务','<label for="jobMode">执行方式</label><select id="jobMode"><option value="check">本地复算 · 不调用模型</option><option value="codex">团队分析 · 使用 Codex 额度</option></select><p id="hint" class="muted">运行模拟销售数据核对，生成独立的复算报告。适合首次试跑。</p>'+
     '<div id="fields" hidden><label for="jobGoal">任务目标</label><textarea id="jobGoal" maxlength="600" rows="2" placeholder="例如，分析本月销售变化并列出证据缺口"></textarea>'+
     '<label for="jobFile">材料 · inbox 中的单份文件</label><select id="jobFile"><option value="">选择材料</option>'+options(opts.files)+'</select>'+
     '<p class="muted">支持 UTF-8 的 txt、csv、tsv、md、json，单份 ≤ 64 KiB。添加文件后重新打开此窗口。</p>'+
     '<label for="jobNote">参考方法（可选）</label><select id="jobNote"><option value="">不引入其他资料</option>'+options(opts.notes)+'</select>'+
     '<label><input type="checkbox" id="approval"> 我确认可以将目标、所选材料和方法交给 Codex 处理，同意本任务最多调用 4 次 Codex CLI。</label></div>'+
     '<label for="delay">开始时间</label><select id="delay"><option value="0">现在排队</option><option value="1">1 分钟后</option><option value="15">15 分钟后</option><option value="60">1 小时后</option><option value="1440">24 小时后</option></select>'+
     '<p class="muted">计划执行期间需保持电脑唤醒和服务终端运行。</p><div id="formError" role="alert"></div><button class="btn primary" id="submitJob">提交本地复算</button>');
   function validate(){
     const business=$('jobMode').value==='codex';
     $('fields').hidden=!business;
     $('hint').textContent=business?'研究员与执行员分别处理原件，审核员独立核对。通过后再提炼方法。':'运行模拟销售数据核对，生成独立的复算报告。适合首次试跑。';
     $('formError').textContent=business&&!opts.available?'未找到可用的 Codex CLI。':business&&!opts.files.length?'请先把脱敏材料放进项目的 inbox 文件夹。':'';
     $('submitJob').textContent=business?'提交团队分析':'提交本地复算';
     $('submitJob').disabled=business&&(!opts.available||!$('jobGoal').value.trim()||!$('jobFile').value||!$('approval').checked)
   }
   ['jobMode','jobGoal','jobFile','jobNote','approval'].forEach(id=>$(id).oninput=validate);
   $('submitJob').onclick=async()=>{
     const payload={mode:$('jobMode').value,delay:+$('delay').value};
     if(payload.mode==='codex')Object.assign(payload,{goal:$('jobGoal').value,source:$('jobFile').value,method:$('jobNote').value,approved:$('approval').checked});
     const button=$('submitJob');button.disabled=true;
     try{
       const {key}=await api('submit',payload);
       selected=key;$('modal').close();toast('已加入队列');await poll();
     }catch(err){button.disabled=false;$('formError').textContent=err.message+' 请先检查队列再重试。'}
   }
 };
 let wxState='',wxDialog='',wxTimer;
 const wxLabel=()=>wxState&&wxState!=='关闭'?'企业微信 · '+wxState:'企业微信';
 async function drawWX(s,force=false){
   wxState=s.state;
   if($('wecom'))$('wecom').textContent=wxLabel();
   if(!force&&(!$('modal').open||!$('wxBox')))return;
   if(force||wxDialog!==s.state){
     wxDialog=s.state;
     let body='';
     if(s.state==='关闭'){
       body='<p>使用企业微信智能机器人的<strong>长连接</strong>模式。请在机器人管理页查看 Bot ID 与 Secret。使用专用机器人，以免影响已有连接。</p>'+
        '<label for="wxBot">Bot ID</label><input id="wxBot" autocomplete="off" maxlength="512" spellcheck="false">'+
        '<label for="wxSecret">Secret</label><input type="password" id="wxSecret" autocomplete="new-password" maxlength="512">'+
        '<p class="muted">凭据通过本机接口交给官方 SDK，仅用于本次连接，不写入项目。请勿发送到聊天里。</p>'+
        '<label><input id="wxRead" type="checkbox"> 允许连接此机器人并接收配对指令</label><button class="btn primary" id="wxStart">连接并生成配对码</button>'
     }else if(s.state==='配对中'){
       body='<p>用手机在企业微信里单聊刚才添加的机器人，发送下方完整指令。请勿在群里发送。</p><div class="wxCode">'+e('AI 配对 '+s.code)+'</div><p class="muted">收到后，页面会显示发送者账号，由你确认是否启用。此步骤不会自动回复。</p>'
     }else if(s.state==='已验证'){
       const opts=await api('wx/setup');
       body='<p>请核对刚发送配对码的成员账号</p><div class="wxCode">'+e(s.uid)+'</div>'+
         '<label><input id="wxSend" type="checkbox"> 允许向该账号单聊回复帮助、任务编号、确认码、进度和完成状态</label>'+
         '<label><input id="wxExcerpt" type="checkbox"> 允许收到「AI 报告」时回传本次配对下已完成任务的报告前 420 字（可选）</label>'+
         '<label for="wxFile">允许手机分析的材料</label><select id="wxFile"><option value="">仅本地模拟复算，不使用额度</option>'+opts.files.map(f=>'<option value="'+e(f)+'">'+e(f)+'</option>').join('')+'</select>'+
         '<p class="muted">业务材料请先放在 inbox 中。启用时读取所选文件的当前版本。</p>'+
         '<label id="wxCost" hidden><input id="wxMeter" type="checkbox"> 允许将选定材料交给 Codex。手机再次确认后运行，每次最多 4 个角色调用，每次配对最多 3 项业务任务。</label>'+
         '<button class="btn primary" id="wxEnable">确认接收人并启用</button>'
     }else if(s.state==='在线'){
       body='<p>已配对账号　<strong>'+e(s.uid)+'</strong></p><p>可用材料　'+e(s.source||'模拟销售表')+'</p><p>报告节选　'+(s.excerpts?'按指令发送':'关闭')+'</p><div class="wxCode">AI 复算<br>AI 进度 1<br>AI 报告 1'+(s.source?'<br>AI 分析 找出主要变化并列明依据':'')+'</div><p>可在手机单聊发送以上指令。只有本次配对创建的任务能通过手机查询。断开或服务重启后需重新配对。</p>'
     }
     if(!force&&(!$('modal').open||!$('wxBox')))return;
     modal('企业微信 · '+s.state,'<section id="wxBox"><p id="wxNote" class="muted"></p>'+body+'<p role="status" class="msg" id="wxError"></p>'+(s.state==='关闭'?'':'<button class="btn" id="wxStop">断开连接</button>')+'</section>');
     const action=async(path,data)=>{
       try{await drawWX(await api('wx/'+path,data),true)}
       catch(err){if($('wxError'))$('wxError').textContent=err.message}
     };
     if($('wxStart'))$('wxStart').onclick=()=>{
       const secret=$('wxSecret').value.trim();
       $('wxSecret').value='';
       action('prepare',{bot:$('wxBot').value.trim(),secret,read:$('wxRead').checked});
     };
     if($('wxEnable')){
       $('wxFile').onchange=()=>{$('wxCost').hidden=!$('wxFile').value};
       $('wxEnable').onclick=()=>action('enable',{uid:s.uid,send:$('wxSend').checked,excerpts:$('wxExcerpt').checked,source:$('wxFile').value,metered:$('wxMeter').checked});
     }
     if($('wxStop'))$('wxStop').onclick=()=>action('stop',{});
   }
   if($('wxNote'))$('wxNote').textContent=s.note+(s.left?'　剩余 '+Math.ceil(s.left/60)+' 分钟':'')+(s.last?'　最近指令 '+s.last:'');
 }
 $('modal').addEventListener('close',()=>{if($('wxBox')){$('content').replaceChildren();wxDialog=''}});
 const loadWX=async(force=false)=>{
   try{await drawWX(await api('wx/status'),force)}
   catch(err){if(force)toast('无法连接调度中心。')}
 };
 loadWX();wxTimer=setInterval(()=>{if($('wxBox')||wxState!=='关闭')loadWX()},2200);
 $('compose').disabled=true;poll();setInterval(poll,2000);
})();
