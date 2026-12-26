import importlib.util,json,threading,time,datetime,re,email.utils,os
from email.parser import BytesParser
from email import policy
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
ROOT=Path(__file__).parent;STORE=ROOT.parent/'app-data';LOCK=threading.Lock();SYNC_STATUS={'running':False,'error':None}
exspec=importlib.util.spec_from_file_location('customer_exclusions',ROOT/'customer-exclusions.py');exclusions=importlib.util.module_from_spec(exspec);exspec.loader.exec_module(exclusions)
dspec=importlib.util.spec_from_file_location('delivery_tracking',ROOT/'delivery-tracking.py');delivery=importlib.util.module_from_spec(dspec);dspec.loader.exec_module(delivery)

pspec=importlib.util.spec_from_file_location('send_policy',ROOT/'send-policy.py');send_policy=importlib.util.module_from_spec(pspec);pspec.loader.exec_module(send_policy)

def auto_submitted(value):
 return value.partition(';')[0].strip().lower() in {'auto-generated','auto-replied'}

def is_automatic(body, subject=''):
 from html import unescape
 # Remove quoted history before considering any text-based signals.
 body=re.split(r'<blockquote\b|<[^>]+\bclass=["\'][^"\']*\bgmail_quote\b',body,maxsplit=1,flags=re.I)[0]
 text=unescape(display_body(body))
 text=re.split(r'^\s*(?:>+|On .{1,500} wrote:\s*$|From:\s|发件人[：:]|[- ]*Original Message[- ]*$)',text,maxsplit=1,flags=re.I|re.M)[0]
 text=re.sub(r'^\s*(?:hi|hello|dear)\s+[^,\n]{1,80},\s*','',text,flags=re.I)
 opening=' '.join(text.split())[:650]
 acknowledgement=(
  r'(?:thank(?:s| you) for (?:(?:contacting|reaching out to) us|getting in touch)[!.]?\s+)?'
  r'(?:(?:we would like to acknowledge that )?(?:we (?:have )?received|we(?:’|\x27)ve received) your (?:support )?(?:request|enquiry|inquiry|message|email)\b'
  r'|your (?:support )?(?:request|enquiry|inquiry|message|email) (?:has been|was) received\b)'
 )
 ticket_created=(
  r'\b(?:ticket|case|support request)(?:\s+#?[\w-]*\d[\w-]*)?\s+(?:has been|was|is now) (?:created|logged|opened|registered)\b'
  r'|\b(?:we (?:have )?|and )(?:created|logged|opened|registered) (?:a |your )?(?:support )?(?:ticket|case)\b'
 )
 next_response=r'\b(?:our team|an agent|a representative|someone|we)\s+will\s+(?:be reviewing|review|respond|reply|get back|contact)\b'
 if re.match(acknowledgement,opening,re.I) and re.search(ticket_created,opening,re.I):
  return True
 # A generic acknowledgement needs a response-time or service-hours signal.
 receipt=re.match(acknowledgement,opening,re.I)
 if receipt:
  after_receipt=opening[receipt.end():]
  follow_up=r'[,!.]?\s*(?:and\s+)?(?:we\s+)?will\s+(?:get back to you|respond|reply)\b'
  service_hours=r'\b(?:respond|reply) within \d+ (?:working |business )?(?:hours?|days?)\b|\b(?:customer service )?(?:opening|business) hours\b'
  if re.match(follow_up,after_receipt,re.I) and re.search(service_hours,after_receipt,re.I):
   return True
 if (re.match(r'(?:a |your )?(?:support )?(?:ticket|case|support request)\b',opening,re.I)
     and re.search(ticket_created,opening,re.I) and re.search(next_response,opening,re.I)):
  return True
 if (re.match(r'(?:您好[，,！!]?\s*)?(?:我们)?(?:已|已经)收到您(?:的|提交的)(?:请求|邮件|咨询|反馈)',opening)
     and re.search(r'(?:已|已经)(?:为您)?(?:创建|建立|生成)工单|工单(?:已|已经)(?:创建|建立|生成)',opening)):
  return True
 explicit=r'out of (?:the )?office|this is an automated|automatically generated|automatic reply|auto.?reply|abwesenheitsnotiz|automatische antwort|automatyczna odpowiedź|r[ée]ponse\s+automatique|自动回复|不在办公室'
 return bool(re.match(explicit,opening,re.I)
             or re.match(r'\s*(?:\[\s*)?(?:'+explicit+r')\b',subject,re.I)
             or re.match(r'ihre anfrage ist bei uns eingegangen',opening,re.I))

def display_body(body):
 if not re.search(r'<(?:html|body|div|p|br|table)\b', body, re.I):return body.replace('\r','')
 from html.parser import HTMLParser
 class Reader(HTMLParser):
  def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0
  def handle_starttag(self,tag,attrs):
   if tag in ('script','style'):self.hidden+=1
   if tag in ('br','p','div','tr','li') and not self.hidden:self.parts.append('\n')
  def handle_endtag(self,tag):
   if tag in ('script','style'):self.hidden=max(0,self.hidden-1)
   if tag in ('p','div','tr','li') and not self.hidden:self.parts.append('\n')
  def handle_data(self,data):
   if not self.hidden:self.parts.append(data)
 reader=Reader();reader.feed(body);return ''.join(reader.parts).strip()


def apply_email_edits(customers):
 path=STORE/'email-edits.json'
 edits=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
 for c in customers:
  identity=c.get('model','')+'|'+c.get('customer','')
  if identity in edits:c['procurementEmail']=edits[identity]
 return customers
def apply_customer_edits(customers):
 path=STORE/'customer-edits.json'
 edits=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
 if not edits:return customers
 for c in customers:
  fields=edits.get(customer_key(c))
  if fields:
   for k in EDITABLE_FIELDS:
    if k in fields:c[k]=fields[k]
 return customers
EDITABLE_FIELDS=('customer','country','procurementName','procurementEmail')
def customer_key(c):return ('row:'+c['rowId']) if c.get('rowId') else '|'.join(str(c.get(k) or '') for k in ('model','customer','procurementEmail'))
def deleted():
 try:return json.loads((STORE/'deleted-customers.json').read_text(encoding='utf-8'))
 except FileNotFoundError:return []
from mail_connection import Mailbox, MailboxError, protect
import base64,hashlib
CONFIG = STORE/'mail-settings.json'

def mailbox_settings():
 return json.loads(CONFIG.read_text(encoding='utf-8')) if CONFIG.exists() else {}

def mail_store(settings):
 identity=json.dumps([settings[k] for k in ('host','port','username','sentFolder')])
 return STORE/'mailboxes'/hashlib.sha256(identity.encode()).hexdigest()

def atomic(name,data):
 import uuid
 p=STORE/name;tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,p)
def timestamp(m):
 try:
  date=email.utils.parsedate_to_datetime(m['date'])
  # RFC 5322 uses -0000 for UTC when the sender's local zone is unknown.
  if date.tzinfo is None and re.search(r'\s-0000(?:\s|\(|$)',m['date']):
   date=date.replace(tzinfo=datetime.timezone.utc)
  return date.timestamp()
 except:return 0
def addresses(v):return {a.lower() for _,a in email.utils.getaddresses([v]) if '@' in a}
def message_ids(value):return set(re.findall(r'<[^<>\s]+>',str(value or '')))

def reply_matches(message,addr,sent):
 if addr in addresses(message.get('from','')):return True
 refs=message_ids(message.get('in-reply-to',''))|message_ids(message.get('references',''))
 return bool(refs and any(addr in addresses(out.get('to','')) and refs & message_ids(out.get('message-id','')) for out in sent))

def is_delivery_notice(message):
 sender=addresses(message.get('from',''))
 return (any(address.partition('@')[0]=='mailer-daemon' for address in sender)
         or bool(re.match(r'\s*(?:undeliverable|delivery failed|delivery status notification\b|退信)',message.get('subject',''),re.I)))

def customer_headers(folder,customers,mail,cache_dir):
 cache_path=cache_dir/('mail-cache-'+folder+'.json')
 cache=json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.exists() else {'lastUid':0,'messages':[],'validity':None}
 addresses_set={(c.get('procurementEmail') or c.get('companyEmail') or '').strip().lower() for c in customers}
 header_version=3 if folder=='INBOX' else 2
 backfill=cache.get('headerVersion')!=header_version or not addresses_set.issubset(set(cache.get('coveredAddresses',[])))
 if backfill:
  cache.update(lastUid=0,messages=[])
 sent_cache=cache_dir/'mail-cache-Sent.json'
 sent_headers=json.loads(sent_cache.read_text(encoding='utf-8')).get('messages',[]) if folder=='INBOX' and sent_cache.exists() else []
 known_sent_ids=set().union(*(message_ids(h.get('message-id','')) for h in sent_headers if addresses(h.get('to','')) & addresses_set)) if sent_headers else set()
 messages=cache['messages'];fetched=0
 with mail.imap_connection() as client:
  mail.select_folder(client,folder)
  validity=client.response('UIDVALIDITY')[1]
  validity=str(validity)
  if cache.get('validity') and cache['validity']!=validity:raise RuntimeError('Mailbox UIDVALIDITY changed; history must be rebuilt')
  # ALL returns only identifiers, not bodies or headers. Fetch only identifiers after the saved checkpoint.
  status,result=client.uid('search',None,'ALL')
  if status!='OK':raise RuntimeError('Cannot list mailbox identifiers')
  uids=[u for u in result[0].split() if int(u)>cache['lastUid']]
  SYNC_STATUS.update(phase=folder,totalNew=len(uids),processed=0)
 for start in range(0,len(uids),500):
  with mail.imap_connection() as client:
   mail.select_folder(client,folder)
   if str(client.response('UIDVALIDITY')[1])!=validity:
    raise RuntimeError('Mailbox UIDVALIDITY changed during sync')
   for offset in range(start,min(start+500,len(uids)),100):
    selected=uids[offset:offset+100]
    status,parts=client.uid('fetch',b','.join(selected),'(UID BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE MESSAGE-ID AUTO-SUBMITTED IN-REPLY-TO REFERENCES)])')
    if status!='OK':raise RuntimeError('Incremental header fetch failed')
    for part in parts:
     if not isinstance(part,tuple):continue
     uid=re.search(rb'UID (\d+)',part[0])
     if not uid:raise RuntimeError('Missing UID in header response')
     msg=BytesParser(policy=policy.default).parsebytes(part[1].replace(b'\r\r\n',b'\r\n'));field='From' if folder=='INBOX' else 'To'
     refs=message_ids(str(msg.get('In-Reply-To','')))|message_ids(str(msg.get('References','')))
     if not (addresses(str(msg.get(field,''))) & addresses_set) and not (folder=='INBOX' and refs & known_sent_ids):continue
     messages.append({'uid':uid[1].decode(),**{k.lower():str(msg.get(k,'')) for k in ['From','To','Subject','Date','Message-ID','In-Reply-To','References','Auto-Submitted']}})
    fetched+=len(selected);cache.update(lastUid=max(map(int,selected)),messages=messages,validity=validity,headerVersion=header_version,coveredAddresses=sorted(addresses_set))
    if not backfill:atomic(cache_path,cache)
    SYNC_STATUS.update(processed=fetched)
 cache['validity']=validity;cache['headerVersion']=header_version;cache['coveredAddresses']=sorted(addresses_set);atomic(cache_path,cache)
 SYNC_STATUS[folder+'New']=fetched
 return messages

def latest_body(folder,message,mail,cache_dir):
 path=cache_dir/('body-'+folder+'-'+message['uid']+'.json')
 if path.exists():return json.loads(path.read_text(encoding='utf-8'))['body']
 body=mail.read_email(message['uid'],folder,30000)['body'];atomic(path,{'body':body});return body

def summarize_latest(body):
 from html import unescape
 body=re.sub(r'<(script|style)\b[^>]*>.*?</\1>','',body,flags=re.I|re.S)
 body=unescape(re.sub(r'<[^>]+>',' ',body))
 lines=[]
 for line in body.splitlines():
  line=line.strip()
  if re.match(r'^(On .+wrote:|From:|发件人[：:]|[-_]{5,}|>+|Sent from|Best regards|Kind regards|Regards[,，]?$)',line,re.I):break
  if line and not re.fullmatch(r'(Hi|Hello|Dear)\b.{0,45}[,，]?',line,re.I):lines.append(line)
 text=' '.join(lines)
 return text[:650]+('…' if len(text)>650 else '') if text else '正文为空或仅含附件。'

def sync():
 if not CONFIG.exists() or not LOCK.acquire(False):return
 SYNC_STATUS.update(running=True,error=None)
 try:
  settings=mailbox_settings()
  mail=Mailbox(settings,protect(base64.b64decode(settings['credential']),decrypt=True).decode())
  cache_dir=mail_store(settings);cache_dir.mkdir(parents=True,exist_ok=True)
  customers=apply_customer_edits(apply_email_edits(json.loads((STORE/'model-pages.json').read_text(encoding='utf-8-sig')))); blocked=set(deleted()); customers=[c for c in customers if customer_key(c) not in blocked and not exclusions.is_excluded(c)]; sent=customer_headers('Sent',customers,mail,cache_dir);inbox=customer_headers('INBOX',customers,mail,cache_dir);failures=delivery.collect(mail,cache_dir,lambda name,data:atomic(cache_dir/name,data));threads=[]
  for c in customers:
   for field in ('latestText','customerText','customerSummary','customerReplyDate','latestDirection','latestUid','latestFolder','latestDate','analysisPending'):
    c.pop(field,None)
   addr=(c.get('procurementEmail') or c.get('companyEmail') or '').strip().lower()
   if '@' not in addr:continue
   outgoing=[m for m in sent if addr in addresses(m['to']) and timestamp(m)>0 and datetime.datetime.fromtimestamp(timestamp(m),datetime.timezone.utc).year>1970];incoming=[m for m in inbox if not is_delivery_notice(m) and reply_matches(m,addr,sent)]
   outgoing.sort(key=timestamp,reverse=True);incoming.sort(key=timestamp,reverse=True)
   outgoing=list({m.get('message-id') or m['uid']:m for m in reversed(outgoing)}.values());outgoing.sort(key=timestamp,reverse=True)
   failed=[m for m in outgoing if delivery.failed_send(m,addr,failures,outgoing)]
   outgoing=[m for m in outgoing if m not in failed]
   c['bouncedHistory']=[{'uid':m['uid'],'subject':m.get('subject',''),'date':m.get('date','')} for m in failed]
   c['bouncedCount']=len(failed)
   c['sentHistory']=[{'date':datetime.datetime.fromtimestamp(timestamp(m),datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M'),'subject':m.get('subject',''),'uid':m['uid']} for m in outgoing]
   c['sentCount']=len(c['sentHistory'])
   human=[];automatic_count=0
   for message in incoming:
    if auto_submitted(message.get('auto-submitted','')):automatic_count+=1;continue
    body=latest_body('INBOX',message,mail,cache_dir)
    if is_automatic(body,message.get('subject','')):automatic_count+=1;continue
    human.append(message);break
   c['automaticReplyCount']=automatic_count;c['replySummaryPending']=False;incoming=human
   c['summary']='';c['hasProgress']=False
   c['hasReply']=bool(incoming);c['status']='待我回复' if incoming and (not outgoing or timestamp(incoming[0])>timestamp(outgoing[0])) else ('等待客户回复' if outgoing else '尚未发现往来')
   c['sentDate']=''
   if outgoing:c['sentDate']=datetime.datetime.fromtimestamp(timestamp(outgoing[0]),datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
   if outgoing or incoming:
    if incoming:
     folder='Sent' if outgoing and timestamp(outgoing[0])>timestamp(incoming[0]) else 'INBOX'
     latest=incoming[0] if folder=='INBOX' else outgoing[0]
     body=latest_body(folder,latest,mail,cache_dir)
     summary_path=STORE/('summary-'+folder+'-'+latest['uid']+'.json')
     summary=''
     customer_body=display_body(latest_body('INBOX',incoming[0],mail,cache_dir))
     detail=dict(model=c['model'],customer=c['customer'],email=addr,status=c['status'],hasReply=True,hasProgress=c['hasProgress'],date=datetime.datetime.fromtimestamp(timestamp(latest),datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M'),subject=latest['subject'],replyFrom=incoming[0].get('from',''),summary=summary,latestText=display_body(body),customerSummary='',customerText=customer_body,analysisPending=True,customerReplyDate=datetime.datetime.fromtimestamp(timestamp(incoming[0]),datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M'),latestDirection='outgoing' if folder=='Sent' else 'incoming',latestUid=latest['uid'],latestFolder=folder)
     c.update({k:detail[k] for k in ('summary','latestText','customerSummary','customerReplyDate','latestDirection','latestUid','latestFolder','customerText','analysisPending')});c['latestDate']=detail['date']
     detail['customerReplyAt']=datetime.datetime.fromtimestamp(timestamp(incoming[0]),datetime.timezone(datetime.timedelta(hours=8))).isoformat(sep=' ',timespec='seconds')
     threads.append(detail)
  send_policy.apply(customers)
  atomic('model-pages.json',customers);atomic('live-mail.json',dict(customers=customers,threads=threads,matchedInbox=len(inbox),matchedSent=len(sent),syncedAt=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),error=None,mailboxId=cache_dir.name));STATE_CACHE['body']=None
 except Exception as e:
  SYNC_STATUS['error']=str(e)
  atomic('sync-error.json',{'error':str(e),'time':datetime.datetime.now().isoformat()})
 finally:
  SYNC_STATUS['running']=False
  with (STORE/'sync-history.jsonl').open('a',encoding='utf-8') as log:log.write(json.dumps(dict(SYNC_STATUS,time=datetime.datetime.now().isoformat()),ensure_ascii=False)+'\n')
  LOCK.release()
def loop():
 while True:sync();time.sleep(1800)
STATE_CACHE={'body':None,'time':0}

def returned_replies():
 path=STORE/'returned-replies.json'
 return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

def reply_thread_key(thread):
 return json.dumps([thread['model'],thread['customer'],thread['email'].strip().lower()],ensure_ascii=False)

def customer_thread_key(customer):
 return reply_thread_key({**customer,'email':customer.get('procurementEmail') or customer.get('companyEmail') or ''})

def customer_reply_at(thread):
 return thread.get('customerReplyAt') or thread.get('customerReplyDate','')

def filter_cached_replies(state):
 returned=returned_replies().get(state.get('mailboxId',''),{})
 customers={customer_thread_key(c):c for c in state['customers']}
 visible=[]
 for thread in state['threads']:
  key=reply_thread_key(thread)
  customer=customers.get(key)
  cutoff=returned.get(customer_key(customer)) if customer else None
  incoming_subject=thread.get('subject','') if thread.get('latestDirection')=='incoming' else ''
  delivery_notice=is_delivery_notice({'from':thread.get('replyFrom',''),'subject':incoming_subject})
  if delivery_notice or (cutoff and customer_reply_at(thread)<=cutoff):
   if customer:
    customer.update(hasReply=False,status='等待客户回复' if customer.get('sentCount') else '尚未发现往来')
  else:
   visible.append(thread)
 state['threads']=visible

class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT),**kwargs)
 def do_GET(self):
  if self.path.startswith('/api/state'):
   now=time.time();body=STATE_CACHE['body'] if STATE_CACHE['body'] and now-STATE_CACHE['time']<3 else None
   if body is None:
    state=json.loads((STORE/'live-mail.json').read_text(encoding='utf-8'));apply_customer_edits(apply_email_edits(state['customers']));keys=deleted();rules=exclusions.load_rules();state['customers']=[c for c in state['customers'] if customer_key(c) not in keys and not exclusions.is_excluded(c,rules)];filter_cached_replies(state);send_policy.apply(state['customers']);state['modelNames']=json.loads((STORE/'model-names.json').read_text(encoding='utf-8')) if (STORE/'model-names.json').exists() else {};state['deletedKeys']=keys;state['syncStatus']=SYNC_STATUS.copy();settings=mailbox_settings();state['mailConfigured']=bool(settings);state['mailSettings']={k:settings[k] for k in ('host','port','username','sentFolder') if k in settings};state.pop('scope',None);state['syncedAt']=state.get('syncedAt') if settings and state.get('mailboxId')==mail_store(settings).name else None;body=json.dumps(state,ensure_ascii=False).encode();STATE_CACHE.update(body=body,time=now)
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(body);return
  super().do_GET()
 def do_POST(self):
  STATE_CACHE['body']=None
  if self.path=='/api/return-customer':
   if self.headers.get('Origin') not in ('http://127.0.0.1:8766','http://localhost:8766',None) or self.headers.get_content_type()!='application/json':
    self.send_error(403);return
   if not LOCK.acquire(False):
    self.send_error(409,'Mailbox sync in progress');return
   try:
    size=int(self.headers.get('Content-Length','0'))
    if not 0<size<=8192:raise ValueError()
    request=json.loads(self.rfile.read(size))
    state=json.loads((STORE/'live-mail.json').read_text(encoding='utf-8'))
    customers=apply_customer_edits(apply_email_edits(state['customers']))
    customer=next((c for c in customers if customer_key(c)==request['key']),None)
    if not customer or request['key'] in deleted() or exclusions.is_excluded(customer):
     self.send_error(404);return
    identity=customer_thread_key(customer)
    thread=next((t for t in state['threads'] if reply_thread_key(t)==identity),None)
    date=request['customerReplyDate']
    if not thread or not date or customer_reply_at(thread)!=date:
     self.send_error(409,'Reply changed');return
    returned=returned_replies()
    returned.setdefault(state.get('mailboxId',''),{})[request['key']]=date if len(date)>16 else date+':59+08:00'
    atomic('returned-replies.json',returned)
    STATE_CACHE['body']=None
    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b'{"saved":true}')
   except (ValueError,KeyError,TypeError):
    self.send_error(400)
   except OSError:
    self.send_error(500)
   finally:
    LOCK.release()
   return
  if self.path=='/api/mail-settings':
   if self.headers.get('Origin') not in ('http://127.0.0.1:8766','http://localhost:8766',None) or self.headers.get_content_type()!='application/json':
    self.send_error(403);return
   if not LOCK.acquire(False):
    self.send_error(409,'Mailbox sync in progress');return
   try:
    size=int(self.headers.get('Content-Length','0'))
    if not 0<size<=8192:raise ValueError()
    value=json.loads(self.rfile.read(size))
    settings={k:value[k].strip() for k in ('host','username','sentFolder')}
    settings['port']=int(value['port']);password=value['password']
    if not re.fullmatch(r'[A-Za-z0-9.-]{1,253}',settings['host']) or not 1<=settings['port']<=65535 or not settings['username'] or not password or not isinstance(password,str):
     raise ValueError()
    if any(ord(ch)<32 for ch in settings['sentFolder']+settings['username']):
     raise ValueError()
    Mailbox(settings,password).verify()
    settings['credential']=base64.b64encode(protect(password.encode())).decode()
    atomic(CONFIG.name,settings)
   except Exception as exc:
    message=str(exc) if isinstance(exc,MailboxError) else (
     '无法连接 IMAP 服务器，请核对地址、端口和网络。' if isinstance(exc,OSError)
     else '邮箱配置无效，请核对各项填写内容。')
    body=json.dumps({'error':message},ensure_ascii=False).encode('utf-8')
    self.send_response(400);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(body);return
   finally:
    LOCK.release()
   STATE_CACHE['body']=None
   threading.Thread(target=sync,daemon=True).start()
   self.send_response(204);self.end_headers();return
  if self.path=='/api/model-name':
   try:
    body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));model=body['model'];name=body['name'].strip()
    if not isinstance(model,str) or not name or len(name)>160:raise ValueError('Invalid model name')
    path=STORE/'model-names.json';names=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if any(k!=model and v==name for k,v in names.items()):raise ValueError('Duplicate model name')
    names[model]=name;atomic(path.name,names);self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(json.dumps({'modelNames':names},ensure_ascii=False).encode())
   except Exception:self.send_error(400)
   return
  if self.path=='/api/customer-edit':
   try:
    body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));updates=body['updates']
    if not isinstance(updates,list) or len(updates)>500:raise ValueError('Invalid updates')
    base=json.loads((STORE/'model-pages.json').read_text(encoding='utf-8-sig'))
    rows={customer_key(c):c for c in base}
    edit_path=STORE/'customer-edits.json';edits=json.loads(edit_path.read_text(encoding='utf-8')) if edit_path.exists() else {}
    email_path=STORE/'email-edits.json';email_edits=json.loads(email_path.read_text(encoding='utf-8')) if email_path.exists() else {}
    for item in updates:
     key=str(item.get('key',''))
     if key not in rows:raise ValueError('Unknown row')
     fields={k:str(item[k]).strip() for k in EDITABLE_FIELDS if k in item}
     if 'customer' in fields and (not fields['customer'] or len(fields['customer'])>200):raise ValueError('Invalid customer')
     if 'procurementEmail' in fields and fields['procurementEmail'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',fields['procurementEmail']):raise ValueError('Invalid email')
     edits.setdefault(key,{}).update(fields)
     old=rows[key];email_edits.pop(old.get('model','')+'|'+old.get('customer',''),None)
    atomic('customer-edits.json',edits);atomic('email-edits.json',email_edits)
    for filename in ['model-pages.json','live-mail.json']:
     target=STORE/filename
     if target.exists():
      value=json.loads(target.read_text(encoding='utf-8-sig'))
      affected=value if isinstance(value,list) else value['customers']
      apply_customer_edits(apply_email_edits(affected));atomic(filename,value)
    threading.Thread(target=sync,daemon=True).start()
    self.send_response(200);self.end_headers();self.wfile.write(b'{"saved":true}')
   except Exception:self.send_error(400)
   return
  if self.path=='/api/email':
   try:
    body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));updates=body['updates']
    path=STORE/'email-edits.json';edits=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    for item in updates:
     address=item['email'].strip()
     if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',address):raise ValueError('Invalid email')
     edits[item['model']+'|'+item['customer']]=address
    atomic('email-edits.json',edits)
    for filename in ['model-pages.json','live-mail.json']:
     target=STORE/filename
     if target.exists():
      value=json.loads(target.read_text(encoding='utf-8-sig'));apply_customer_edits(apply_email_edits(value if isinstance(value,list) else value['customers']));atomic(filename,value)
    threading.Thread(target=sync,daemon=True).start()
    self.send_response(200);self.end_headers();self.wfile.write(b'{"saved":true}')
   except Exception:self.send_error(400)
   return
  if self.path=='/api/send-record':
   try:
    body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
    address=str(body.get('email','')).strip().lower(); subject=str(body.get('subject','')).strip(); message_id=str(body.get('messageId','')).strip(); sent_at=str(body.get('sentAt','')).strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',address) or not subject or len(subject)>300 or len(message_id)>500:raise ValueError('Invalid send record')
    stamp=sent_at or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    value=json.loads((STORE/'model-pages.json').read_text(encoding='utf-8-sig')); rows=value if isinstance(value,list) else value['customers']
    row=next((c for c in rows if (c.get('procurementEmail') or c.get('companyEmail') or '').strip().lower()==address),None)
    if row is None:raise ValueError('Unknown customer')
    history=list(row.get('sentHistory') or [])
    identity=message_id or '|'.join((stamp,subject,address))
    if not any(str(x.get('uid',''))==identity for x in history):
     history.insert(0,{'date':stamp,'subject':subject,'uid':identity})
    row['sentHistory']=history;row['sentCount']=len(history);row['sentDate']=history[0].get('date',stamp);row['cycleSentCount']=int(row.get('cycleSentCount') or 0)+1;row['hasReply']=False;row['status']='等待客户回复'
    atomic('model-pages.json',rows)
    live_path=STORE/'live-mail.json';live=json.loads(live_path.read_text(encoding='utf-8-sig'));live_rows=live.get('customers',[])
    for item in live_rows:
     if (item.get('procurementEmail') or item.get('companyEmail') or '').strip().lower()==address:item.update(row)
    live['customers']=live_rows;atomic('live-mail.json',live);STATE_CACHE['body']=None
    self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(json.dumps({'saved':True,'email':address},ensure_ascii=False).encode());return
   except Exception:self.send_error(400);return
  if self.path!='/api/delete':self.send_error(404);return
  try:
   body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));key=body['key'];keys=deleted()
   exclusions.remember_deleted(key)
   if key not in keys:keys.append(key)
   atomic('deleted-customers.json',keys);self.send_response(200);self.end_headers();self.wfile.write(b'{"saved":true}')
  except Exception:self.send_error(400)
 def end_headers(self):self.send_header('Cache-Control','no-store');super().end_headers()
if __name__=='__main__':
 STORE.mkdir(exist_ok=True)
 model_path=STORE/'model-pages.json'
 if not model_path.exists():
  atomic(model_path.name,[])
 if not (STORE/'live-mail.json').exists():
  atomic('live-mail.json',{'customers':json.loads(model_path.read_text(encoding='utf-8-sig')),
                           'threads':[],'syncedAt':None})
 server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
 threading.Thread(target=loop,daemon=True).start();server.serve_forever()
