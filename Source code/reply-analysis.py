import json,hashlib,re,urllib.request,urllib.parse,sys,html
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'vendor'))
from langdetect import detect,DetectorFactory
DetectorFactory.seed=0
VERSION=3
AUTO=re.compile(r'(we have received your (inquiry|enquiry|message).{0,220}(processing|respond)|ihre anfrage ist bei uns eingegangen|out of (the )?office|this is an automated|automatically generated|automatic reply|autoreply|abwesenheitsnotiz|automatische antwort|自动回复|不在办公室)',re.I|re.S)

def latest_text(body):
 body=body.replace('\r','');body=re.sub(r'<(script|style)\b[^>]*>.*?</\1>','',body,flags=re.I|re.S);body=html.unescape(re.sub(r'<[^>]+>',' ',body));lines=[]
 for line in body.splitlines():
  line=line.strip()
  if line.startswith('>') or re.match(r'^(Il .+ha scritto:|On .+wrote:|Le .+écrit|Am .+schrieb)',line,re.I):continue
  if re.match(r'^(On .+wrote:|From:|De:|发件人[：:]|[-_]{3,}|>+|Sent from|Best regards|Kind regards|Regards\b|Mit freundlichen|Atenciosamente|DISCLAIMER)',line,re.I):break
  if re.match(r'^\[cid:|^https?://|^www\.|^[+\d ()-]{7,}$',line,re.I):continue
  if line and not re.match(r'^(Hi|Hello|Dear)\s+[\w -]{0,30}[,，!]?$|^(Morning|Good morning|Bom dia)[ ,，!]*$',line,re.I):lines.append(line)
 return ' '.join(lines)

def analyze(body,subject,store):
 key=hashlib.sha256((str(VERSION)+subject+'\n'+body).encode()).hexdigest();path=store/('reply-analysis-'+key+'.json')
 if path.exists():return json.loads(path.read_text(encoding='utf-8'))
 text=latest_text(body)
 if AUTO.search(text[:3500]) or AUTO.search(subject):result={'kind':'automatic','summary':'自动通知：对方已收到邮件或当前无法处理，尚未提供人工业务回复。','progress':False}
 else:
  # Extract the newest author's statements before translating; quoted sales pitches are excluded.
  sentences=re.split(r'(?<=[.!?。！？])\s+',text);selected=[];size=0
  for sentence in sentences:
   if size+len(sentence)>1200:break
   selected.append(sentence);size+=len(sentence)
   if len(selected)>=4:break
  excerpt=' '.join(selected) or text[:450]
  if not excerpt:result={'kind':'pending','summary':'正文为空，需核对附件或原邮件。','progress':False}
  else:
   try:
    if re.search(r'[\u4e00-\u9fff]',excerpt) and len(re.findall(r'[\u4e00-\u9fff]',excerpt))>len(excerpt)/4:translated=excerpt
    else:
     language=detect(text) if len(text)>35 else 'en'
     chunks=[]
     for sentence in selected or [excerpt]:
      for offset in range(0,len(sentence),400):chunks.append(sentence[offset:offset+400])
     output=[]
     for chunk in chunks:
      url='https://api.mymemory.translated.net/get?'+urllib.parse.urlencode({'q':chunk,'langpair':language+'|zh-CN'})
      with urllib.request.urlopen(url,timeout=25) as response:value=json.load(response)
      if str(value.get('responseStatus'))!='200':raise ValueError('Translation unavailable')
      output.append(html.unescape(value['responseData']['translatedText']))
     translated=' '.join(output)
    if not re.search(r'[\u4e00-\u9fff]',translated):raise ValueError('No Chinese translation')
    negative=bool(re.search(r'不感兴趣|不需要|不考虑|不再|停止|取消订阅|不要.{0,8}(联系|邮件)',translated))
    progress=not negative and bool(re.search(r'报价|价格|价目|购买|采购|订单|订购|最小.{0,3}(量|数量)|想.{0,5}(了解|购买)|更多.{0,4}(细节|详情)|产品.{0,5}(列表|清单)|发送.{0,8}(目录|清单)',translated))
    result={'kind':'human','summary':'客户表示：'+translated+('（以上为最新正文要点，后续内容已省略。）' if len(excerpt)<len(text) else ''),'progress':progress}
   except Exception:return {'kind':'pending','summary':'中文概括暂未生成，待下次更新重试；暂不判断业务进展。','progress':False}
 if result['kind']!='pending':path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 return result
