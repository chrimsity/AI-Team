'use strict';
// Input/output are private pipes to the local scheduler. Never log SDK frames.
const {WSClient,generateReqId}=require('./sdk.cjs');
const lines=require('node:readline').createInterface({input:process.stdin});
const emit=data=>process.stdout.write(JSON.stringify(data)+'\n');
const silent=()=>{};
let client,verified=false;
const replies=new Map();
function end(){
  if(client)client.disconnect();
  process.exit(0)
}
function connect(cfg){
  client=new WSClient({botId:cfg.id,secret:cfg.secret,maxReconnectAttempts:4,maxAuthFailureAttempts:1,
    logger:{debug:silent,info:silent,warn:silent,error:silent}});
  client.on('authenticated',()=>{verified=true;emit({type:'ready'})});
  client.on('event.disconnected_event',()=>{emit({type:'taken'});end()});
  client.on('disconnected',()=>{verified=false;emit({type:'lost'})});
  client.on('error',err=>{
    if(err?.code==='WS_AUTH_FAILURE_EXHAUSTED'||err?.code==='WS_RECONNECT_EXHAUSTED'){
      emit({type:'error'});end()
    }
  });
  client.on('message.text',frame=>{
    const b=frame.body, text=b.text?.content?.trim(),uid=b.from?.userid;
    if(!verified||b.chattype!=='single'||b.msgtype!=='text'||!uid||!b.msgid||!text?.startsWith('AI ')||text.length>640)return;
    if(b.create_time && Math.abs(Date.now()/1000-Number(b.create_time)/(Number(b.create_time)>1e12?1000:1))>120)return;
    if(replies.size>100)replies.delete(replies.keys().next().value);
    replies.set(b.msgid,{headers:frame.headers,uid});
    emit({type:'cmd',uid,id:b.msgid,text});
  });
  client.connect()
}
lines.on('line',async line=>{
  try{
    const x=JSON.parse(line);
    if(!client&&x.type==='init')return connect(x);
    if(x.type!=='send'||!verified)return emit({type:'failed'});
    if(x.reply){
      const request=replies.get(x.reply); replies.delete(x.reply);
      if(request?.uid!==x.uid)return emit({type:'failed'});
      await client.replyStream({headers:request.headers},generateReqId('stream'),x.body,true);
    }else{
      await client.sendMessage(x.uid,{msgtype:'markdown',markdown:{content:x.body}});
    }
    emit({type:'sent'})
  }catch{emit({type:'failed'})}
});
lines.on('close',end);process.on('SIGTERM',end);
