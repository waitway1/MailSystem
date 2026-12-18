import json,re,os,threading
RULE_LOCK=threading.RLock()
from pathlib import Path
from urllib.parse import urlparse
STORE=Path(__file__).parent.parent/'app-data'
def norm(v):return re.sub(r'[^a-z0-9\u4e00-\u9fff]','',str(v).lower())
def remember_deleted(key, customer=None):
 with RULE_LOCK:
  path=STORE/'excluded-customers.json'
  rules=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
  candidates=[customer] if customer else []
  for filename in ('model-pages.json','live-mail.json'):
   source=STORE/filename
   if not source.exists():continue
   value=json.loads(source.read_text(encoding='utf-8-sig'))
   rows=value if isinstance(value,list) else value.get('customers',[])
   candidates.extend(c for c in rows if (('row:'+c['rowId']) if c.get('rowId') else '|'.join(str(c.get(k) or '') for k in ('model','customer','procurementEmail')))==key)
  if not candidates:
   parts=key.split('|')
   if len(parts)>2:candidates=[{'customer':parts[1],'procurementEmail':parts[2]}]
  changed=False
  for c in candidates:
   name=c.get('customer') or c.get('name') or ''
   emails={str(c.get(k) or '').strip().lower() for k in ('procurementEmail','companyEmail','email')}-{''}
   host=(urlparse(c.get('website') or '').hostname or '').lower().removeprefix('www.')
   matches=[r for r in rules if norm(r.get('name',''))==norm(name)] if name else []
   if matches:r=matches[0]
   else:
    r={'name':name,'email':'','domains':[],'reason':'用户删除，不再采集或恢复'};rules.append(r);changed=True
   for k,vals in [('emails',emails),('domains',{host} if host else set())]:
    old=set(r.get(k,[]));new=old|vals
    if new!=old:r[k]=sorted(new);changed=True
   if not r.get('email') and emails:r['email']=sorted(emails)[0];changed=True
  if changed:
   tmp=path.with_name(path.name+'.exclusion.tmp');tmp.write_text(json.dumps(rules,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)
  return rules

def load_rules():
 rules=json.loads((STORE/'excluded-customers.json').read_text(encoding='utf-8')) if (STORE/'excluded-customers.json').exists() else []
 legacy=json.loads((STORE/'deleted-customers.json').read_text(encoding='utf-8-sig')) if (STORE/'deleted-customers.json').exists() else []
 for key in legacy:
  p=key.split('|')
  if len(p)>2:rules.append({'name':p[1],'email':p[2],'domains':[]})
 return rules

def is_excluded(customer,rules=None):
 if rules is None:rules=load_rules()
 name=norm(customer.get('customer') or customer.get('name') or '')
 emails={str(customer.get(k) or '').strip().lower() for k in ('procurementEmail','companyEmail','email')}-{''}
 host=(urlparse(customer.get('website') or '').hostname or '').lower().removeprefix('www.')
 return any((name and name==norm(r.get('name',''))) or bool(emails & ({r.get('email','').lower()} | set(r.get('emails',[])))) or (host and any(host==d or host.endswith('.'+d) for d in r.get('domains',[]) if d)) for r in rules)
