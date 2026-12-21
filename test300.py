from engine import *
def sample(i,name='demo.stp',mode='oil'):
    d=bytearray(256)
    def put(offset,value,fmt='f'):struct.pack_into('<'+fmt,d,offset,value)
    put(0,9000,'i')
    put(12,3,'i')
    put(44,40)
    braking=mode=='oil' and i%200<50
    bump=mode=='bump' and 50<=i%150<85
    put(128,.02 if braking else (.08 if bump else .10))
    put(132,.06 if bump else .07)
    put(160,.8 if braking else 0)
    put(172,40)
    put(176,40)
    put(180,1,'i')
    put(184,1,'i')
    return HEADER.pack(b'GPB1',1,i/50,0,name.encode(),b'BSB23_BMW_M1000RR_23',b'Demo')+d
from timing import Timing
from itertools import permutations
from types import SimpleNamespace
import cockpit,performance,adapt
from unittest.mock import patch
f=decode(sample(0,mode='normal'))
for x,y in [(1.,0.),(.999,.001)]:
 for reverse in (True,False):
  t=Timing();a=f._replace(pos=x,time=120);b=f._replace(pos=y,time=120.02)
  t.tick(a,None)
  if reverse:t.finish(a,1,120000)
  t.tick(b,a)
  t.finish(b,1,120000)
  assert len(t.marks)==1 and t.marks[0]['official']
def phase(j,hit):
 return dict(start=j,x=0,z=0,ux=1,uz=0,mode='brake',gear=2,lean=2,load=.5,speed=30,tyre=90,fuel=4,weather=0,temp=30,seconds=1,hits={11:.5} if hit else {})
m=adapt.Memory();ctx=('a',);m.context=ctx
m.remember(ctx,b'a',b'b',[11],[phase(i,1) for i in range(3)],'Fork')
assert 'pending' in m.assess(ctx,b'b',[phase(i,0) for i in range(2)])[0]
assert not m.votes and m.pending and not m.chart
assert 'Reduced' in m.assess(ctx,b'b',[phase(i,0) for i in range(3)])[0]
assert m.votes=={11:1} and not m.pending
def check(idx,times):
 rec=SimpleNamespace(session=None,model='demo',track='demo',reported_setup='a',conflicting_bike=False,conflict='',live_name='a',path=None,base=b'a')
 rows=[dict(reason='' if n>0 else 'off',time=abs(n),fuel=4,weather=0,temp=32,number=i+1,off=0,source='test') for i,n in enumerate(times)]
 r=dict(eligible=True,roads=[1])
 with patch.object(performance,'audit',return_value=rows),patch.object(performance,'exposure',return_value=(0,360,0)):
  idx.report(rec,r)
 return r
for ts in permutations([120,110,110]):
 idx=performance.Index()
 assert check(idx,ts)['index']==100 and idx.base['cost']==110
idx=performance.Index()
assert check(idx,[129.545,-125.800,129.497,127.473])['index']==100
assert idx.base['pace']==129.497 and idx.base['n']==3
old=idx.last
assert check(idx,[120,120])['comparison_status']=='Early comparison' and idx.last is old
assert cockpit.trial_title(dict(feedback=['Worsened'],chart=['compare',.2,.3]))=='Review previous setup'
assert cockpit.trial_title(dict(feedback=['Reduced'],chart=['compare',.2,.1],comparison_status='Within variation'))=='Retest'
print('Apex 3 crossing, trials, baseline permutations and synthetic R1 passed')
