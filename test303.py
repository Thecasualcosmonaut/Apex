"""Check setup recognition without shipping rider files."""
import pathlib, tempfile, struct, sys
from test302 import f,record
import engine,benchmark,insights,live,performance,sessionfile
def check(path,expected):
 data=path.read_bytes()
 result,status=live.lookup((path.name,engine.BMW_ID,'Demo'),[path.parent])
 assert result and result[1]==data,status
 for late in (False,True):
  r=record()
  for i in range(300):
   r.add(f._replace(setup=path.name,time=i*.02,speed=35,vz=35,z=.7*i,front_speed=35,rear_speed=35))
   if i==270 and not late:r.bind(*result)
  rep=r.finish()
  if late:
   idx=performance.Index()
   lines=idx.report(r,rep)
   with tempfile.TemporaryDirectory() as d:
    p=pathlib.Path(d)/'test.apex'
    sessionfile.save(p,sessionfile.capture(r,rep,lines,idx,{}, {},0))
    state,idx,r=sessionfile.load(p)
    rep=state['report']
    r.match(path);insights.matched_tires(r,rep)
  assert rep['rubber']==expected,rep['rubber']
  assert rep['balance']['tires'][1][1]==('Reached' if expected[1][0]=='SC0' else 'Below')
  assert 'pending_heat' not in rep
 assert data==path.read_bytes()
 print(path.name,expected,'live and restored OK')
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'F-SC1 R-SCX.stp'
 b=bytearray(244); b[:6]=bytes.fromhex('c85393451601')
 b[6:6+len(engine.BMW_ID)]=engine.BMW_ID.encode()
 for a,c in ((2,2),(3,1)):
  struct.pack_into('<II',b,152,a,c)
  p.write_bytes(b)
  check(p,((('SC1',95),('SC0',110)) if a==2 else (('SC2',90),('SCX',115))))
 r=engine.Recording({},p,3,[None,None])
 r.compounds=['SCQ','Auto'];r.targets=[None,108]
 assert benchmark.tires(r)==(('SCQ',105),('Custom',108))
 r.compounds=['Auto']*2;r.targets=None
 for i in range(6):
  struct.pack_into('<II',b,152,i,i);r.base=bytes(b)
  assert [n for n,t in benchmark.tires(r)]==[w[i] for w in benchmark.ORDER]
 struct.pack_into('<II',b,152,99,6);r.base=bytes(b)
 assert benchmark.tires(r)==(('',None),('',None))
 r.conflict='mismatch'
 assert benchmark.tires(r)==(('',None),('',None))
for p,e in zip(sys.argv[1:],[(('SC1',95),('SC0',110)),(('SC2',90),('SCX',115))]):
 check(pathlib.Path(p),e)
