from engine import *
A = Path('demo.stp')
def sample(i,name=A.name,mode='oil'):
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
import proxy
rec=Recording({},None,3,[None,None]);p=proxy.Proxy()
def send(packet):
 b=p.parse(packet)
 if b:rec.receive(b)
def split(state):
 send(b'splt\0'+struct.pack('<4i',state,1,10000,0))
def lap(num):
 send(b'lap \0'+struct.pack('<4i',num,0,20000,0))
for n in range(1400):
 body=bytearray(sample(n,mode='normal')[316:])
 struct.pack_into('<f',body,32,n*.8)
 struct.pack_into('<ff',body,152,.8,.8)
 if n in range(100,120) or n in range(300,330) or n in range(1300,1320):struct.pack_into('<f',body,176,55)
 send(b'data\0'+struct.pack('<ii',2,n*20)+body)
 if n==1:lap(1);split(1)
 if n==200:split(0)
 if n==900:split(1)
 if n==1200:split(0);lap(2);lap(2)
r=rec.finish()
print([(e['when'],e['where']) for e in r['events']])
assert [e['when'] for e in r['events']]==['S/F −00:02.000','L2  00:02.000','L3  00:02.000']
assert r['events'][1]['where']=='~80 m from S/F'
assert len(rec.session.timing.marks)==2
s=Session();f=decode(sample(1))
s.feed(f._replace(time=1,pos=.999));s.feed(f._replace(time=1.02,pos=.001,z=.8))
assert abs(s.timing.marks[0]['time']-1.01)<.0001
