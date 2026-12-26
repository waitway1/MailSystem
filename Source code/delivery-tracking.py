import json,re,email.utils,hashlib,datetime
from email.parser import BytesParser
from email import policy

def parsed_date(value):
 date=email.utils.parsedate_to_datetime(value)
 if date.tzinfo is None:
  date=date.replace(tzinfo=datetime.timezone.utc)
 return date

CANDIDATE=re.compile(r'mailer-daemon|postmaster|mailsupport\.aliyun|undeliver|delivery.{0,25}(fail|status)|failure notice|退信|退回|multipart/report',re.I)

def text_content(part):
 raw=part.get_payload(decode=True) or b''
 charset=part.get_content_charset() or 'utf-8'
 try:return raw.decode(charset)
 except (UnicodeError,LookupError):
  for charset in ('utf-8','gb18030'):
   try:return raw.decode(charset)
   except UnicodeError:pass
 return raw.decode('utf-8',errors='replace')

def parse_report(raw):
 raw=raw.replace(b'\r\r\n',b'\r\n');msg=BytesParser(policy=policy.default).parsebytes(raw);originals=[];failed=set();texts=[];ids=set()
 for part in msg.walk():
  if part.get_content_type()=='message/delivery-status':
   for block in part.get_payload():
    if str(block.get('Action','')).lower()=='failed' or str(block.get('Status','')).startswith('5.'):
     value=str(block.get('Final-Recipient') or block.get('Original-Recipient') or '')
     failed.update(re.findall(r'[\w.+%-]+@[\w.-]+',value.lower()))
    for k in ('Original-Message-ID','X-Original-Message-ID'):
     if block.get(k):ids.add(str(block[k]).strip())
  if part.get_content_maintype()=='text':texts.append(text_content(part))
  if part.get_content_type()=='text/rfc822-headers':originals.append(BytesParser(policy=policy.default).parsebytes((part.get_payload(decode=True) or b'').replace(b'\r\r\n',b'\r\n')))
  if part.get_content_type()=='message/rfc822':originals.extend(part.get_payload())
  if part.get_content_maintype()=='application':
   payload=(part.get_payload(decode=True) or b'').replace(b'\r\r\n',b'\r\n')
   if re.search(rb'(?im)^(From|To|Message-ID):',payload):originals.append(BytesParser(policy=policy.default).parsebytes(payload))
 text='\n'.join(texts)
 # Aliyun reports include the original message as an .eml attachment.
 aliyun='mailsupport.aliyun' in str(msg.get('From','')).lower()
 if not failed and aliyun:
  failed.update(re.findall(r'(?:无法发送到|无法投递到|收信地址)\s*[:：]?\s*([\w.+%-]+@[\w.-]+)',text,re.I))
 if not failed and re.search(r'undeliver|failure|failed|退信|退回',str(msg.get('Subject','')),re.I):
  failed.update(re.findall(r'(?:Final-Recipient:\s*rfc822;|Original-Recipient:\s*rfc822;)\s*([\w.+%-]+@[\w.-]+)',text,re.I))
 if aliyun and not failed:
  # Restrict recipients to attached originals, never all addresses in quoted text.
  for original in originals:
   failed.update(a.lower() for _,a in email.utils.getaddresses([str(original.get('To',''))]) if '@' in a)
 if not failed:return []
 reports=[]
 for original in originals:
  mid=str(original.get('Message-ID','')).strip()
  if mid:ids.add(mid)
  reports.append(dict(recipients=sorted(failed),messageIds=sorted(ids),subject=str(original.get('Subject','')),date=str(original.get('Date','')),reportDate=str(msg.get('Date',''))))
 if not reports and aliyun:
  subject_match=re.search(r'(?m)^\s*主题\s*[:：]\s*(.+)$',text)
  date_match=re.search(r'时间\s*[:：]\s*(\d{4})年(\d{1,2})月(\d{1,2})日\s+(\d{2}:\d{2}:\d{2})',text)
  if subject_match and date_match:
   import datetime
   year,month,day,clock=date_match.groups();dt=datetime.datetime.fromisoformat(f'{int(year):04d}-{int(month):02d}-{int(day):02d}T{clock}+08:00')
   reports.append(dict(recipients=sorted(a.lower() for a in failed),messageIds=[],subject=subject_match[1].strip(),date=email.utils.format_datetime(dt),reportDate=str(msg.get('Date',''))))
 if not reports and ids:reports.append(dict(recipients=sorted(failed),messageIds=sorted(ids),subject='',date='',reportDate=str(msg.get('Date',''))))
 return reports

def collect(mail,store,atomic):
 path=store/'delivery-failures.json';cache=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'folders':{},'reports':[]}
 with mail.imap_connection() as client:
  status,folders=client.list()
  if status!='OK':raise RuntimeError('Cannot list folders for bounce detection')
  names=['INBOX']
  for line in folders:
   if line and re.search(rb'\\(Trash|Junk)',line,re.I):
    match=re.search(rb'"([^" ]+)"\s*$',line)
    if match:names.append(match[1].decode())
  for folder in names:
   status,_=client.select('"'+folder+'"',readonly=True)
   if status!='OK':raise RuntimeError('Cannot inspect bounce folder '+folder)
   validity=str(client.response('UIDVALIDITY')[1]);checkpoint=cache['folders'].get(folder,{})
   start=checkpoint.get('lastUid',0) if checkpoint.get('validity')==validity else 0
   status,res=client.uid('search',None,'ALL')
   if status!='OK':raise RuntimeError('Cannot list bounce identifiers')
   uids=[u for u in res[0].split() if int(u)>start]
   for offset in range(0,len(uids),100):
    selected=uids[offset:offset+100];status,parts=client.uid('fetch',b','.join(selected),'(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT CONTENT-TYPE)])')
    if status!='OK':raise RuntimeError('Cannot inspect bounce headers')
    for entry in parts:
     if not isinstance(entry,tuple):continue
     headers=BytesParser(policy=policy.default).parsebytes(entry[1])
     if not CANDIDATE.search(str(headers)):continue
     uid=re.search(rb'UID (\d+)',entry[0])[1].decode();name='bounce-'+('' if folder=='INBOX' else folder+'-')+uid+'.eml';rawpath=store/name
     if rawpath.exists():raw=rawpath.read_bytes()
     else:
      status,result=client.uid('fetch',uid,'(BODY.PEEK[])')
      if status!='OK':raise RuntimeError('Cannot read bounce report')
      raw=next((p[1] for p in result if isinstance(p,tuple)),None)
      if raw is None:raise RuntimeError('Empty bounce report')
      rawpath.write_bytes(raw)
     cache['reports'].extend(parse_report(raw))
    cache['folders'][folder]={'lastUid':max(map(int,selected)),'validity':validity};atomic(path.name,cache)
 overrides=store/'delivery-confirmed-failures.json'
 if overrides.exists():return cache['reports']+json.loads(overrides.read_text(encoding='utf-8'))
 return cache['reports']

def failed_send(message,recipient,reports,outgoing):
 mid=str(message.get('message-id','')).strip();recipient=recipient.lower()
 for report in reports:
  if recipient not in report['recipients']:continue
  if mid and mid in report['messageIds']:return True
  # Reports without an original Message-ID may use the server's receipt time.
  if not report['messageIds'] or not mid:
   try:
    report_date=parsed_date(report['date'])
    delta=abs((parsed_date(message['date'])-report_date).total_seconds())
   except (ValueError,TypeError,KeyError):continue
   if delta==0:return True
   # Some providers stamp the delivery report a few seconds after the
   # original message. Match a unique same-subject candidate within two
   # minutes when the report has no original Message-ID.
   if not report['messageIds'] and delta<=120:
    candidates=[]
    for candidate in outgoing:
     try:
       candidate_delta=abs((parsed_date(candidate['date'])-report_date).total_seconds())
     except (ValueError,TypeError,KeyError):continue
     if candidate_delta<=120:candidates.append(candidate)
    if len(candidates)==1 and candidates[0]==message:return True
 return False
