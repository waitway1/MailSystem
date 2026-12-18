import calendar,datetime
TZ=datetime.timezone(datetime.timedelta(hours=8))

def next_month(dt):
 year=dt.year+(dt.month==12);month=dt.month%12+1
 return dt.replace(year=year,month=month,day=min(dt.day,calendar.monthrange(year,month)[1]))

def apply(customers,now=None):
 now=now or datetime.datetime.now(TZ);groups={}
 for c in customers:
  key=(c.get('companyId') or str(c.get('customer') or c.get('procurementEmail') or '').strip().casefold())
  groups.setdefault(key,[]).append(c)
 for rows in groups.values():
  history={}
  for c in rows:
   for m in c.get('sentHistory',[]):
    try:date=datetime.datetime.strptime(m['date'],'%Y-%m-%d %H:%M').replace(tzinfo=TZ)
    except (KeyError,ValueError,TypeError):continue
    history[m.get('uid') or (m['date'],m.get('subject',''))]=(date,m)
  count=0;until=None;cycle=[]
  for date,m in sorted(history.values(),key=lambda x:x[0]):
   if date>now:continue
   if until:
    if date<until:continue
    count=0;cycle=[];until=None
   count+=1;cycle.append(m)
   if count==5:until=next_month(date)
  if until and now>=until:count=0;cycle=[];until=None
  for c in rows:
   c.update(cycleSentCount=count,cycleSentHistory=cycle,sendBlocked=bool(until),sendBlockedUntil=until.isoformat() if until else '',sendRemaining=max(0,5-count),sendLimit=5)
 return customers
