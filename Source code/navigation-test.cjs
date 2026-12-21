const fs=require('fs'),vm=require('vm'),path=require('path');
const script=fs.readFileSync(path.join(__dirname,'check.js'),'utf8');
const store={};
function run(){
 const nodes={},handlers={},noop=()=>{};
 const ctx={
  localStorage:{getItem:k=>(k in store?store[k]:null),setItem:(k,v)=>store[k]=String(v)},
  window:{scrollX:0,scrollY:0,innerWidth:1440,innerHeight:900,addEventListener:noop,scrollTo:noop},
  document:{
   getElementById:id=>nodes[id]||(nodes[id]={}),
   addEventListener:(type,fn)=>{(handlers[type]||(handlers[type]=[])).push(fn)},
   querySelectorAll:()=>[],
   createElement:()=>({style:{cssText:''},appendChild:noop,addEventListener:noop}),
   body:{appendChild:noop},
   visibilityState:'visible'
  },
  setTimeout,clearTimeout,setInterval:()=>0,
  fetch:()=>Promise.resolve({ok:false}),
  console,alert:noop,prompt:()=>null
 };
 vm.createContext(ctx);vm.runInContext(script,ctx);
 return {ctx,nodes,handlers};
}
let a=run();
if(!a.nodes.content.innerHTML.includes('正在读取客户数据'))throw Error('loading state missing');
// 旧视图（总览/数据来源）应回落到客户列表
store['customer-workspace-page']='overview';
let r=run();
vm.runInContext("loaded=true",r.ctx);
if(store['customer-workspace-page']!=='models')throw Error('legacy view should fall back to models');
for(const page of ['models','mail']){
 vm.runInContext(`page='${page}';render()`,r.ctx);
 if(!r.nodes.content.innerHTML)throw Error('empty content: '+page);
 if(store['customer-workspace-page']!==page)throw Error('route not persisted: '+page);
}
vm.runInContext("page='models';render()",r.ctx);
const html=r.nodes.content.innerHTML;
if(!html.includes('chips model-switch'))throw Error('model chips missing');
if(!html.includes('<table class="table"'))throw Error('customer table missing');
if(!r.nodes.nav.innerHTML.includes('客户回复'))throw Error('nav label missing');
const ths=(html.match(/<th[ >]/g)||[]).length;
if(ths!==6)throw Error('expected 6 columns, got '+ths);
for(const word of ['采购负责人','采购邮箱','还可发送','暂停发送至','有效发送','<th>状态','sup class="num"','data-email-edit'])
 if(html.includes(word))throw Error('stale content: '+word);
if(!html.includes('<th>邮箱</th>'))throw Error('email column missing');
vm.runInContext("data.push({rowId:'r1',model:'M',customer:'ACME',country:'美国',procurementName:'John',procurementEmail:'a@b.com',status:'等待客户回复'});editingEmails=true;render()",r.ctx);
const editHtml=r.nodes.content.innerHTML;
for(const field of ['customer','country','procurementEmail'])
 if(!editHtml.includes('data-edit-field="'+field+'"'))throw Error('edit field missing: '+field);
vm.runInContext("editingEmails=false;render()",r.ctx);
// 满轮客户沉底
vm.runInContext("data.push({rowId:'r2',model:'M',customer:'BLOCKED-ONE',procurementEmail:'b@b.com',sendBlocked:true,cycleSentCount:5,sendBlockedUntil:'2027-01-14T01:30:00+08:00'});render()",r.ctx);
const sortedHtml=r.nodes.content.innerHTML;
if(!sortedHtml.includes('BLOCKED-ONE'))throw Error('blocked row missing');
if(sortedHtml.indexOf('ACME')>sortedHtml.indexOf('BLOCKED-ONE'))throw Error('full-cycle rows not moved to bottom');
vm.runInContext("page='mail';render()",r.ctx);
if(!r.nodes.content.innerHTML.includes('mail-list'))throw Error('mail list missing');
if(r.nodes.content.innerHTML.includes('list-meta'))throw Error('list-meta still present');
if(r.nodes.content.innerHTML.includes(' · 等待客户回复'))throw Error('status text still in mail summary');
vm.runInContext("insights=[{model:'M',customer:'ACME',hasReply:true,latestText:'original reply'}];render()",r.ctx);
const replyHtml=r.nodes.content.innerHTML;
r.nodes.content.innerHTML=replyHtml.replace('data-reply-key="acme"','data-reply-key="acme" open');
vm.runInContext('render()',r.ctx);
if(!r.nodes.content.innerHTML.includes('data-reply-key="acme" open'))throw Error('unchanged refresh rebuilt the reply list');
r.ctx.document.querySelectorAll=selector=>selector==='.mail-collapse[open]'?[{dataset:{replyKey:'acme'}}]:[];
vm.runInContext("insights[0].latestText='updated reply';render()",r.ctx);
if(!r.nodes.content.innerHTML.includes('updated reply')||!r.nodes.content.innerHTML.includes('data-reply-key="acme" open'))throw Error('updated reply lost its expanded state');
r.ctx.document.querySelectorAll=()=>[];
// 车型切换（单击延迟 260ms 后生效）与重载恢复
vm.runInContext("page='models';render()",r.ctx);
const modelBtn={dataset:{model:'Jetour Traveller T2 配件'}};
for(const fn of (r.handlers.click||[])){
 try{fn({target:{closest:sel=>sel==='.model-switch button'?modelBtn:null}})}catch{}
}
setTimeout(()=>{
 if(store['customer-workspace-model']!=='Jetour Traveller T2 配件')throw Error('model not persisted');
 let b=run();
 if(store['customer-workspace-page']!=='models')throw Error('page lost after reload');
 if(vm.runInContext('window.activeModel',b.ctx)!=='Jetour Traveller T2 配件')throw Error('selected model lost after reload');
 vm.runInContext("page='models';render()",b.ctx);
 console.log('PASS: 两视图 / 旧视图回落 / 路由持久化 / 车型切换与重载 / 表格结构');
},400);
