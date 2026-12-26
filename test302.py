"""Synthetic runs. No game installation or rider files required."""
from engine import Recording,HEADER,decode,BMW_ID
import benchmark, struct, sessionfile, performance, tempfile, pathlib, adapt
from statistics import median
payload=bytearray(256)
struct.pack_into('<i',payload,0,10000)
f=decode(HEADER.pack(b'GPB1',1,0,-1,b'demo.stp',BMW_ID.encode(),b'Demo')+payload)
f=f._replace(front_contact=1,rear_contact=1,gear=1,fork_mm=100,shock_mm=70,weather=0,
 front_mid=94,front_left=95,front_right=95,rear_mid=108,rear_left=107,rear_right=109)
def record():
 return Recording({},None,3,[None,None],roads={1})
def tire(name,pair=None):
 r=record()
 if pair:r.compounds=pair
 for i in range(201):
  r.add(f._replace(setup=name,time=i*.02,speed=35,vz=35,z=.7*i,front_speed=35,rear_speed=35))
 x=r.finish()
 return x['balance']['tires'][1][1],x['balance']['targets']
if __name__=="__main__":
 assert tire('F-SC1 R-SCX.stp')==('Below',[95,115])
 assert tire('SC1-SCO.stp')==('Reached',[95,110])
 assert tire('demo.stp')==('Target unset',[None,None])
 assert tire('demo.stp',['SC1','SC0'])==('Reached',[95,110])
 print('108 C rear test: SCX below, SC0 in range, untagged unknown')
def launch(r,rpm,run,base=0,crash=False,road=1,setup='demo.stp',acc=10):
 z=0
 for i in range(196):
  v=min(32,max(0,(i-23)*acc*.02))
  z+=v*.02
  r.add(f._replace(time=base+i/50,setup=setup,run=run,z=z,speed=v,vz=v,front_speed=v,rear_speed=1.25*v,
   front_contact=road,rear_contact=road,rpm=rpm,gear=1 if v<19 else 2,request=.9,clutch=float(v==0),
   crash=int(crash and i>=126)))
def launches():
 r=record()
 for i,rpm in enumerate([11000,11000,11000,12000,12000,12000]):
  launch(r,rpm,1+i//2,base=(i%2)*4,acc=10 if rpm==11000 else 11)
 launch(r,11000,4,crash=True)
 launch(r,11000,5,road=2)
 launch(r,12000,6,setup='other.stp')
 rr=r.finish()
 assert not r.stopped
 groups=benchmark.groups(rr['rides'])
 assert [len(rows) for _,rows in groups]==[3,3,1],groups
 assert abs(groups[0][1][0]['t60']-59/36)<.001
 idx=performance.Index()
 result=idx.report(r,rr)
 with tempfile.TemporaryDirectory() as d:
  path=pathlib.Path(d)/'demo.apex'
  sessionfile.save(path,sessionfile.capture(r,rr,result,idx,{}, {},0))
  assert sessionfile.load(path)[0]['report']['rides']==rr['rides']
 print('Launch timings verified, crash and grass rejected, seven starts retained across resets and session save')
 return r,rr,result
def squat():
 r=record()
 for i in range(6*120):
  hit=i%120>=54
  mm=45 if hit else 70+((i%120)//10)%3
  r.add(f._replace(time=i/50,speed=35,vz=35,z=.7*i,front_speed=35,rear_speed=35,shock_mm=mm,request=.85 if hit else .15,az=.45 if hit else 0))
 rr=r.finish()
 print([(e['index'],e['peak']) for e in rr['events']][:4], [t for _,t,_ in rr['trials']])
 assert any('Rear preload' in t for _,t,_ in rr['trials'])
def score(issue,n,total):
 m='brake' if issue==17 else 'drive'
 rows=[dict(start=i,mode=m,gear=3,speed=32,lean=2,load=.8,weather=0,temp=30,tyre=105,fuel=4,seconds=1,peak={},hits={}) for i in range(total)]
 events=[dict(index=issue,episode=i,peak={17:66,30:24}[issue],duration=.6) for i in range(n)]
 item=dict(issue=issue,incident=True,auto=True)
 adapt.refine(item,events,rows)
 return item['score']
if __name__=='__main__':
 launches()
 squat()
 assert score(17,4,10)==score(30,4,10)
 assert score(30,4,6)>score(17,6,30)
 print('Front/rear scores at 4/10:',score(17,4,10),score(30,4,10))
