import csv,json
from datetime import datetime,timedelta,timezone
from pathlib import Path
out=Path(__file__).parent/'iris/static/iris/sample_data'; out.mkdir(parents=True,exist_ok=True)
rows=[]
def add(ts,username,action='login',status='success',ip=None,device=None,event_type='authentication',old=None,new=None,target=None,message=''):
    rows.append({'timestamp':ts,'event_type':event_type,'action':action,'status':status,'username':username,'user_id':'U-'+username.upper(),'source_ip':ip,'device_id':device,'old_role':old,'new_role':new,'target_user':target,'message':message})
users=['alice','bob','carol','dave','erin','frank','admin_sam']
ips={'alice':'198.51.100.11','bob':'198.51.100.12','carol':'198.51.100.13','dave':'198.51.100.14','erin':'198.51.100.15','frank':'198.51.100.16','admin_sam':'198.51.100.17'}
base=datetime(2026,12,1,tzinfo=timezone.utc)
for idx,u in enumerate(users):
    for j in range(4):
        t=base+timedelta(days=idx,hours=8+j*2)
        add(t.isoformat().replace('+00:00','Z'),u,ip=ips[u],device='DEV-'+u.upper())
# R01 brute force: six failures within four minutes
for j in range(6): add((datetime(2026,12,10,2,tzinfo=timezone.utc)+timedelta(seconds=48*j)).isoformat().replace('+00:00','Z'),'bob',status='failure',ip='203.0.113.50',device='BOT-1',message='Invalid password')
# Negative case: three failures then success
for j in range(3): add((datetime(2026,12,10,9,tzinfo=timezone.utc)+timedelta(minutes=j)).isoformat().replace('+00:00','Z'),'carol',status='failure',ip=ips['carol'],device='DEV-CAROL')
add('2026-12-10T09:04:00Z','carol',ip=ips['carol'],device='DEV-CAROL')
# R02 + R04 dave: five failures over 8 minutes, success at 9 minutes from new IP/device
for j in range(5): add((datetime(2026,12,11,3,tzinfo=timezone.utc)+timedelta(minutes=2*j)).isoformat().replace('+00:00','Z'),'dave',status='failure',ip='203.0.113.77',device='BOT-2')
add('2026-12-11T03:09:00Z','dave',ip='203.0.113.77',device='DEV-X1')
# R03 password spraying, six distinct accounts
for j,u in enumerate(['alice','bob','carol','dave','erin','frank']): add((datetime(2026,12,12,14,tzinfo=timezone.utc)+timedelta(minutes=j)).isoformat().replace('+00:00','Z'),u,status='failure',ip='192.0.2.99',device='SPRAY-1')
# R04 two unfamiliar successful logins
add('2026-12-13T09:00:00Z','alice',ip='192.0.2.150',device='DEV-X9')
add('2026-12-13T11:00:00Z','carol',ip=ips['carol'],device='DEV-X7')
# R05 role elevations
add('2026-12-14T10:00:00Z','admin_sam',action='change_role',status='success',event_type='authorization',ip=ips['admin_sam'],old='user',new='admin',target='erin')
add('2026-12-14T10:20:00Z','frank',action='change_role',status='success',event_type='authorization',ip=ips['frank'],old='user',new='admin',target='frank')
add('2026-12-14T10:30:00Z','admin_sam',action='change_role',status='success',event_type='authorization',ip=ips['admin_sam'],old='user',new='moderator',target='carol')
add('2026-12-14T10:50:00Z','frank',action='change_role',status='failure',event_type='authorization',ip=ips['frank'],old='admin',new='superadmin',target='frank')
add('2026-12-14T11:00:00Z','admin_sam',action='change_role',status='success',event_type='authorization',ip=ips['admin_sam'],old='admin',new='user',target='erin')
# Keep chronology in source order
fields=['timestamp','event_type','action','status','username','user_id','source_ip','device_id','old_role','new_role','target_user','message']
with open(out/'iris_sample.csv','w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
with open(out/'iris_sample.json','w',encoding='utf-8') as f: json.dump(rows,f,indent=2)
# invalid header file
with open(out/'invalid_headers.csv','w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=['timestamp','event_type','action','username']); w.writeheader(); w.writerow({'timestamp':'2026-12-01T00:00:00Z','event_type':'authentication','action':'login','username':'alice'})
# 10 records: five valid, five distinct invalid records
invalid=[]
for j in range(5): invalid.append({'timestamp':f'2026-12-01T0{j}:00:00Z','event_type':'authentication','action':'login','status':'success','username':f'ok{j}','user_id':f'U{j}','source_ip':f'198.51.100.{j+1}'})
invalid += [
 {'timestamp':'yesterday','event_type':'authentication','action':'login','status':'success','username':'badtime','source_ip':'198.51.100.10'},
 {'timestamp':'2026-12-01T00:00:00Z','event_type':'authentication','action':'scan','status':'success','username':'badaction','source_ip':'198.51.100.10'},
 {'timestamp':'2026-12-01T00:00:00Z','event_type':'authentication','action':'login','status':'success','source_ip':'198.51.100.10'},
 {'timestamp':'2026-12-01T00:00:00Z','event_type':'authentication','action':'login','status':'failure','username':'badip','source_ip':'not-an-ip'},
 {'timestamp':'2026-12-01T00:00:00Z','event_type':'authorization','action':'change_role','status':'success','username':'badrole','user_id':'BR','source_ip':'198.51.100.20','old_role':'user','new_role':'root','target_user':'target'},
]
with open(out/'invalid_rows.csv','w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(invalid)
# insufficient history: two successful logins, should both be skipped for R04
ins=[{'timestamp':'2026-12-01T08:00:00Z','event_type':'authentication','action':'login','status':'success','username':'short','user_id':'U-SHORT','source_ip':'198.51.100.30','device_id':'D1'}, {'timestamp':'2026-12-01T09:00:00Z','event_type':'authentication','action':'login','status':'success','username':'short','user_id':'U-SHORT','source_ip':'198.51.100.31','device_id':'D2'}]
with open(out/'insufficient_history.csv','w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(ins)
print('generated',len(rows),'sample events')
