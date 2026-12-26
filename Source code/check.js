let modelNames={};let renamingModel=false;let modelClickTimer;const modelLabel=m=>modelNames[m]||m;const data=[];let insights=[];window.activeMailModel=localStorage.getItem('customer-workspace-mail-model')||'';const removedKey='customer-workspace-deleted';let removed=[];try{removed=JSON.parse(localStorage.getItem(removedKey)||'[]')}catch{};const customerKey=x=>x.rowId?'row:'+x.rowId:[x.model,x.customer,x.procurementEmail].join('|');let page=localStorage.getItem('customer-workspace-page')||'overview';window.activeModel=localStorage.getItem('customer-workspace-model')||'';const pages=[['models','客户','按完整车型/产品线查看客户'],['mail','客户回复','查看客户往来和邮件信号'],['search','搜索','搜索所有车型的客户']];const $=x=>document.getElementById(x);function esc(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]))}function renderNav(){$('nav').innerHTML=pages.map(p=>`<button class="nav-item ${page===p[0]?'active':''}" ${page===p[0]?'aria-current="page"':''} onclick="page='${p[0]}';render()">${p[1]}</button>`).join('')}let editingEmails=false;let emailSaving=false;let emailEpoch=0;let loaded=false;let refreshing=false;let loadNote='正在读取客户数据…';const isFullCycle=x=>!!(x.sendBlocked||(x.cycleSentCount??0)>=5);
const blockLast=rows=>rows.slice().sort((a,b)=>Number(isFullCycle(a))-Number(isFullCycle(b)));
function customerNameMarkup(value){
  const name = String(value ?? '');
  if (name === 'Ranger XXL / Schmitz + Wieseler GmbH') return 'Schmitz + Wieseler GmbH';
  return esc(name.split(/\s+[/／|]\s+/)[0]);
}
function sendTimeHint(customer){
  const lastSent=customer.sentDate||customer.sentHistory?.[0]?.date;
  let hint=lastSent?`上次发送：${lastSent}`:'暂无发送记录';
  if(customer.sendBlocked&&customer.sendBlockedUntil){
    const nextSend=new Date(customer.sendBlockedUntil).toLocaleString('zh-CN',{hour12:false});
    hint+=`\n下次可发送：${nextSend}`;
  }
  return `<span class="hint" tabindex="0" data-hint="${esc(hint)}" aria-label="${esc(hint)}">!</span>`;
}
function customerSearchResults(){
  if(!loaded)return '<div class="empty">'+loadNote+'</div>';
  const query=($('customer-search').value||'').trim().toLowerCase();
  if(!query)return '';
  const rows=data.filter(row=>[row.customer,row.country,row.procurementEmail,row.companyEmail]
    .some(value=>String(value??'').toLowerCase().includes(query)));
  if(!rows.length)return '<div class="empty" role="status">没有匹配的客户</div>';
  return `<div class="sub" role="status">${rows.length} 条</div>
    <table class="search-results"><thead><tr><th>客户</th><th>国家</th><th>邮箱</th><th>车型</th></tr></thead><tbody>
    ${rows.map(row=>`<tr><td>${customerNameMarkup(row.customer)}</td><td>${esc(row.country)}</td>
      <td>${[...new Set([row.procurementEmail,row.companyEmail].filter(Boolean))].map(esc).join('<br>')}</td>
      <td>${esc(modelLabel(row.model))}</td></tr>`).join('')}
    </tbody></table>`;
}
document.addEventListener('input',event=>{
  if(page==='search'&&event.target.id==='customer-search'&&!event.isComposing){
    $('content').innerHTML=customerSearchResults();
  }
});
function table(rows){return `<div class="panel"><div class="head"><h2>客户列表</h2><span class="sub">${rows.length} 条 ${editingEmails?`<span class="edit-tip">可直接改：客户名 / 国家 / 负责人 / 邮箱</span>`:''}<button onclick="toggleEdit()">${editingEmails?'保存':'编辑'}</button>${editingEmails?` <button onclick="editingEmails=false;render(true)">取消</button>`:''}</span></div><div class="table-wrap"><table class="table${editingEmails?' editing':''}"><thead><tr><th class="row-number" aria-label="序号"></th><th>客户</th><th>国家</th><th>邮箱</th><th>发送记录</th><th>官网</th></tr></thead><tbody>${rows.map((x,i)=>{const k=esc(customerKey(x));const edit=(f,v,ph)=>`<input class="edit-input" data-edit-field="${f}" data-row-key="${k}" data-original="${esc(v||'')}" value="${esc(v||'')}" placeholder="${ph}" aria-label="${ph}">`;const mail=x.procurementEmail||x.companyEmail;return `<tr data-row-key="${k}" class="${customerKey(x)===selectedRowKey?'selected-row':''} ${x.sendBlocked?'send-blocked':''}"><td class="row-number">${i+1}</td><td data-customer-key="${k}">${editingEmails?edit('customer',x.customer,'客户名'):`<div class="name">${customerNameMarkup(x.customer)}</div>`}</td><td>${editingEmails?edit('country',x.country,'国家'):esc(x.country||'')}</td><td>${editingEmails?edit('procurementEmail',mail,'邮箱'):mail?`<a class="link" ${x.sendBlocked?'aria-disabled="true"':`href="mailto:${esc(mail)}"`}>${esc(mail)}</a><button class="copy-email" data-copy-email="${esc(mail)}" title="复制邮箱" aria-label="复制邮箱">⧉</button>`:'—'}</td><td><div class="cycle-count">本轮 ${x.cycleSentCount??0}/5 封${sendTimeHint(x)}</div>${x.bouncedCount?`<div class="meta">退信 ${x.bouncedCount} 次（不计入）</div>`:''}</td><td>${x.website?`<a class="link" target="_blank" href="${esc(x.website)}">打开</a>`:'—'}</td></tr>`}).join('')}</tbody></table></div></div>`}
function replyCustomerKey(thread){
  const matches=data.filter(customer=>customer.model===thread.model &&
    customer.customer===thread.customer &&
    String(customer.procurementEmail||customer.companyEmail||'').trim().toLowerCase()===String(thread.email||'').trim().toLowerCase());
  return matches.length===1 ? customerKey(matches[0]) : '';
}
const mailCustomerKey=row=>String(row.customer||row.procurementEmail||row.email||'').trim().toLowerCase().replace(/\s+/g,' ');
function uniqueMailCustomers(rows){const groups=new Map();for(const row of rows){const key=mailCustomerKey(row);if(!groups.has(key)){groups.set(key,{...row});continue;}const current=groups.get(key);if((row.sentDate||row.date||'')>(current.sentDate||current.date||''))groups.set(key,{...current,...row});const merged=groups.get(key);merged.hasReply=Boolean(current.hasReply||row.hasReply);if(current.status==='待我回复'||row.status==='待我回复')merged.status='待我回复';const history=[...(current.sentHistory||[]),...(row.sentHistory||[])];if(history.length){merged.sentHistory=[...new Map(history.map(m=>[m.uid||[m.date,m.subject].join('|'),m])).values()].sort((a,b)=>b.date.localeCompare(a.date));merged.sentCount=merged.sentHistory.length;}}return [...groups.values()];}
const positionStorageKey='customer-workspace-scroll';let savedViewPositions={};try{savedViewPositions=JSON.parse(localStorage.getItem(positionStorageKey)||'{}')}catch{}const viewScrollPositions=new Map(Object.entries(savedViewPositions));let renderedViewKey=null;let renderedMailHtml='';let selectedRowKey=localStorage.getItem('customer-workspace-selected-row')||'';function saveViewPosition(){if(renderedViewKey===null)return;viewScrollPositions.set(renderedViewKey,{x:window.scrollX,y:window.scrollY,tables:[...document.querySelectorAll('.table-wrap')].map(x=>({top:x.scrollTop,left:x.scrollLeft}))});try{localStorage.setItem(positionStorageKey,JSON.stringify(Object.fromEntries(viewScrollPositions)))}catch{}}let positionSaveTimer;document.addEventListener('scroll',()=>{clearTimeout(positionSaveTimer);positionSaveTimer=setTimeout(saveViewPosition,120)},true);window.addEventListener('pagehide',saveViewPosition);document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')saveViewPosition()});document.addEventListener('click',e=>{const row=e.target.closest('tr[data-row-key]');if(!row)return;selectedRowKey=row.dataset.rowKey;localStorage.setItem('customer-workspace-selected-row',selectedRowKey);document.querySelectorAll('tr[data-row-key]').forEach(x=>x.classList.toggle('selected-row',x.dataset.rowKey===selectedRowKey))});function render(preserveRow=false){
  const previousRows=preserveRow ? [...document.querySelectorAll('tbody tr[data-row-key]')] : [];
  const anchor=previousRows.find(row=>row.getBoundingClientRect().top>=120);
  const anchorTop=anchor?.getBoundingClientRect().top;
  saveViewPosition();if(!pages.some(p=>p[0]===page))page='models';localStorage.setItem('customer-workspace-page',page);renderNav();$('search-tools').hidden=page!=='search';let html='';if(page==='search')html=customerSearchResults();else if(!loaded&&page==='models')html='<div class="empty">'+loadNote+'</div>';else if(page==='models'){let models=[...new Set(data.map(x=>x.model))];let selected=window.activeModel||models[0];html=`<div class="chips model-switch">${models.map(m=>`<button class="chip ${m===selected?'active':''}" data-model="${esc(m)}">${esc(modelLabel(m))}</button>`).join('')}</div>${table(blockLast(data.filter(x=>x.model===selected&&!x.hasReply)))}`}else{const models=[...new Set(data.map(x=>x.model))];const selected=models.includes(window.activeMailModel)?window.activeMailModel:models[0];const rows=uniqueMailCustomers(insights.filter(x=>x.model===selected));html=`<div class="chips model-switch">${models.map(m=>`<button class="chip ${m===selected?'active':''}" data-mail-model="${esc(m)}">${esc(modelLabel(m))}</button>`).join('')}</div><div class="mail-list">${rows.map(x=>{
      const from = (x.replyFrom || '').trim();
      const replyEmail = from.match(/<([^<>]+)>/)?.[1].trim() || from || x.email;
      const rowKey=replyCustomerKey(x);
      return `<details class="mail-collapse" data-reply-key="${esc(mailCustomerKey(x))}" ${replyCustomerKey(x)?`data-customer-key="${esc(replyCustomerKey(x))}"`: ''}><summary><span><b>${customerNameMarkup(x.customer)}</b><small>${esc(replyEmail)}${replyEmail?` <button type="button" class="copy-email" data-copy-email="${esc(replyEmail)}" title="复制邮箱" aria-label="复制邮箱">⧉</button>`:''}</small></span><span class="meta">${esc(x.date)}</span></summary><div class="mail-body">${rowKey&&x.customerReplyDate?`<button type="button" class="return-customer" data-return-customer="${esc(rowKey)}" data-reply-date="${esc(x.customerReplyAt||x.customerReplyDate)}">移回客户列表</button><br>`: ''}<b>${x.latestDirection==='outgoing'?'我最后的回复 · 原文':'客户最新回复 · 原文'}</b><div class="meta">${x.latestDirection==='outgoing'?'我已回复，等待客户回复':x.hasProgress?'客户提出业务需求，待我回复':'客户人工回复，待我处理'}</div><div class="meta">${esc(x.subject)}</div><p style="white-space:pre-wrap">${esc(x.latestText||'正文为空或仅含附件，请查看原邮件。')}</p>${x.latestDirection==='outgoing'?`<div class="suggest"><b>此前客户说了什么</b><div class="meta">${esc(x.customerReplyDate||'')}</div><p style="white-space:pre-wrap">${esc(x.customerText||'')}</p></div>`:''}</div></details>`}).join('')||'<div class="empty">该车型暂无未删除的客户回复记录。</div>'}</div>`
}const viewKey=page==='search'?'search':page==='mail'?'mail|'+(data.some(x=>x.model===window.activeMailModel)?window.activeMailModel:data[0]?.model||''):page+'|'+(window.activeModel||[...new Set(data.map(x=>x.model))][0]||'');const savedScroll=viewScrollPositions.get(viewKey)||{x:0,y:0,tables:[]};const samePage=renderedViewKey&&renderedViewKey.split('|')[0]===page;const windowPosition=samePage?{x:window.scrollX,y:window.scrollY}:savedScroll;
if(page==='mail'){
  if(renderedViewKey===viewKey&&renderedMailHtml===html)return;
  renderedMailHtml=html;
  if(renderedViewKey===viewKey){
    const openKeys=new Set([...document.querySelectorAll('.mail-collapse[open]')].map(detail=>esc(detail.dataset.replyKey)));
    html=html.replace(/<details class="mail-collapse" data-reply-key="([^"]*)"/g,
      (tag,key)=>openKeys.has(key)?tag+' open':tag);
  }
}
$('content').innerHTML=html;
if(page==='search'&&renderedViewKey!=='search')$('customer-search').focus?.({preventScroll:true});
renderedViewKey=data.length?viewKey:null;document.querySelectorAll('.table-wrap').forEach((x,i)=>{const saved=savedScroll.tables[i];if(saved){x.scrollTop=saved.top;x.scrollLeft=saved.left}});window.scrollTo({left:windowPosition.x,top:windowPosition.y,behavior:'instant'});
  if(anchor){
    const matchingRow=[...document.querySelectorAll('tbody tr[data-row-key]')].find(row=>row.dataset.rowKey===anchor.dataset.rowKey);
    if(matchingRow)window.scrollTo({left:windowPosition.x,top:window.scrollY+matchingRow.getBoundingClientRect().top-anchorTop,behavior:'instant'});
  }
}document.addEventListener('click',e=>{const b=e.target.closest('.model-switch button');if(!b)return;clearTimeout(modelClickTimer);modelClickTimer=setTimeout(()=>{if(b.dataset.mailModel){window.activeMailModel=b.dataset.mailModel;localStorage.setItem('customer-workspace-mail-model',window.activeMailModel)}else{window.activeModel=b.dataset.model;localStorage.setItem('customer-workspace-model',window.activeModel)}render()},260)});document.addEventListener('dblclick',async e=>{const b=e.target.closest('.model-switch button');if(!b)return;clearTimeout(modelClickTimer);const model=b.dataset.mailModel||b.dataset.model;renamingModel=true;const name=prompt('修改车型名称',modelLabel(model));if(name===null||!name.trim()||name.trim()===modelLabel(model)){renamingModel=false;return}try{const response=await fetch('/api/model-name',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model,name:name.trim()})});if(!response.ok)throw Error('保存失败');modelNames=(await response.json()).modelNames;render()}catch{alert('车型名称保存失败，请重试')}finally{renamingModel=false}});const menu=document.createElement('div');menu.style.cssText='position:fixed;display:none;z-index:1000;padding:8px 0;background:var(--paper);border:1px solid var(--rule);border-radius:0';const deleteButton=document.createElement('button');deleteButton.textContent='删除客户';deleteButton.style.cssText='border:0;background:none;color:var(--signal);font-size:13px;padding:8px 18px;cursor:pointer';menu.appendChild(deleteButton);document.body.appendChild(menu);let selectedCustomer='';deleteButton.addEventListener('click',async()=>{
  const key=selectedCustomer;
  menu.style.display='none';
  if(!data.some(customer=>customerKey(customer)===key))return;
  try{
    const response=await fetch('/api/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key})});
    if(!response.ok)throw Error('Delete failed');
    insights=insights.filter(thread=>replyCustomerKey(thread)!==key);
    removed=[...new Set([...removed,key])];
    localStorage.setItem(removedKey,JSON.stringify(removed));
    const index=data.findIndex(customer=>customerKey(customer)===key);
    if(index>=0)data.splice(index,1);
    render();
    refreshMail();
  }catch{alert('删除未保存，请重试。');}
});
document.addEventListener('click',async e=>{
  const button=e.target.closest('[data-return-customer]');
  if(!button||button.disabled)return;
  const key=button.dataset.returnCustomer;
  const customer=data.find(row=>customerKey(row)===key);
  if(!customer)return;
  button.disabled=true;
  try{
    const response=await fetch('/api/return-customer',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({key,customerReplyDate:button.dataset.replyDate})
    });
    if(response.status===409){alert('邮件正在同步或回复已更新，请稍后重试。');return;}
    if(!response.ok)throw Error('Return failed');
    emailEpoch++;
    insights=insights.filter(thread=>replyCustomerKey(thread)!==key);
    const row=data.find(item=>customerKey(item)===key);
    if(row)row.hasReply=false;
    render();
  }catch{alert('移回失败，请稍后重试。');}
  finally{button.disabled=false;}
});
document.addEventListener('click',()=>menu.style.display='none');document.addEventListener('keydown',e=>{if(e.key==='Escape')menu.style.display='none';});window.addEventListener('scroll',()=>menu.style.display='none',true);
document.addEventListener('input',e=>{const input=e.target.closest('[data-edit-field]');if(!input)return;for(const other of document.querySelectorAll('[data-edit-field]'))if(other!==input&&other.dataset.rowKey===input.dataset.rowKey&&other.dataset.editField===input.dataset.editField)other.value=input.value;});
async function toggleEdit(){if(emailSaving)return;if(!editingEmails){emailEpoch++;editingEmails=true;render(true);return;}
const inputs=[...document.querySelectorAll('[data-edit-field]')].filter(i=>i.value.trim()!==i.dataset.original);
if(inputs.some(i=>i.dataset.editField==='customer'&&!i.value.trim())){alert('客户名不能为空');return;}
if(inputs.some(i=>i.dataset.editField==='procurementEmail'&&i.value.trim()&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(i.value.trim()))){alert('请填写有效邮箱');return;}
const updates=new Map();for(const i of inputs){const key=i.dataset.rowKey;if(!updates.has(key))updates.set(key,{key});updates.get(key)[i.dataset.editField]=i.value.trim();}
emailSaving=true;emailEpoch++;
try{if(updates.size){const response=await fetch('/api/customer-edit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({updates:[...updates.values()]})});if(!response.ok)throw Error('HTTP '+response.status);const result=await response.json();if(!result.saved)throw Error('未保存');for(const c of data){const u=updates.get(customerKey(c));if(u)for(const k in u)if(k!=='key')c[k]=u[k];}}
editingEmails=false;render(true);document.getElementById('syncTime').textContent='修改已保存';}catch{alert('保存失败，修改仍保留，请重试');}finally{emailSaving=false;}}
let currentMailSettings={};
function openMailSettings(){
  const form=$('mailSettingsForm');
  for(const name of ['host','port','username','sentFolder'])form.elements[name].value=currentMailSettings[name]??(name==='port'?993:'');
  form.elements.password.value='';
  $('mailSettingsStatus').textContent=$('mailRecordTime').title;
  $('mailSettingsDialog').showModal();
}
async function saveMailSettings(event){
  event.preventDefault();
  const form=event.currentTarget;
  const submit=form.querySelector('[type="submit"]');
  submit.disabled=true;
  $('mailSettingsStatus').textContent='正在验证邮箱连接…';
  try{
    const settings=Object.fromEntries(new FormData(form));
    const response=await fetch('/api/mail-settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(settings)});
    if(response.status===409){$('mailSettingsStatus').textContent='正在同步，请稍后再保存。';return;}
    if(!response.ok){
      const reason=await response.json().catch(()=>null);
      $('mailSettingsStatus').textContent=reason?.error||'保存失败，请检查邮箱配置。';
      return;
    }
    form.elements.password.value='';
    $('mailRecordTime').textContent='正在同步邮件…';
    $('mailSettingsDialog').close();
    refreshMail();
  }catch{
    $('mailSettingsStatus').textContent='验证失败，请检查服务器、授权码和已发送文件夹。';
  }finally{submit.disabled=false;}
}
function renderMailStatus(state){
  currentMailSettings=state.mailSettings||{};
  const label=$('mailRecordTime');
  const date=new Date(state.syncedAt);
  if(state.syncedAt&&!Number.isNaN(date.getTime())){
    const options={timeZone:'Asia/Shanghai',year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'};
    label.textContent='最近成功同步：'+date.toLocaleString('zh-CN',options);
  }else label.textContent=state.mailConfigured?(state.syncStatus?.error?'同步失败':'等待首次同步'):'';
  label.title=state.syncStatus?.error?'最近一次同步失败，请检查邮箱配置。':'';
}
document.addEventListener('contextmenu',e=>{
  menu.style.display='none';
  if(window.getSelection()?.toString()||e.target.closest('input, textarea, [contenteditable=true]'))return;
  const item=e.target.closest('[data-customer-key]');if(!item)return;e.preventDefault();selectedCustomer=item.dataset.customerKey;menu.style.display='block';menu.style.left=Math.max(0,Math.min(e.clientX,window.innerWidth-150))+'px';menu.style.top=Math.max(0,Math.min(e.clientY,window.innerHeight-55))+'px';});
document.addEventListener('click',async e=>{const b=e.target.closest('[data-copy-email]');if(!b)return;e.preventDefault();e.stopPropagation();try{await navigator.clipboard.writeText(b.dataset.copyEmail);const old=b.textContent;b.textContent='已复制';setTimeout(()=>b.textContent=old,1200)}catch{b.textContent='复制失败';setTimeout(()=>b.textContent='复制',1200)}});render();async function refreshMail(){if(editingEmails||emailSaving||renamingModel||refreshing)return;refreshing=true;const requestEpoch=emailEpoch;const ctrl=typeof AbortController!=='undefined'?new AbortController():null;const timer=ctrl?setTimeout(()=>ctrl.abort(),8000):null;try{const r=await fetch('/api/state',ctrl?{signal:ctrl.signal}:{});if(!r.ok)return;const state=await r.json();if(editingEmails||emailSaving||requestEpoch!==emailEpoch)return;if(!state.customers.length&&loaded)return;modelNames=state.modelNames||{};removed=[...new Set([...removed,...(state.deletedKeys||[])])];renderMailStatus(state);data.splice(0,data.length,...state.customers.filter(x=>!removed.includes(customerKey(x))));insights=state.threads.filter(x=>x.hasReply===true&&data.some(c=>c.model===x.model&&c.customer===x.customer));loaded=true;render();}catch{loadNote='数据读取超时，正在重试…';const el=document.getElementById('content').querySelector?.('.empty');if(el)el.textContent=loadNote;document.getElementById('syncTime').textContent='数据读取中，请稍候';}finally{if(timer)clearTimeout(timer);refreshing=false;}}refreshMail();setInterval(refreshMail,15000);
