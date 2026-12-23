from test302 import f,record
import benchmark,performance,sessionfile,tempfile,pathlib

def ride():
    r=record()
    for run in range(6):
        speed=30 if run<3 else 32
        for i in range(850):
            t=i/50
            r.add(f._replace(run=run+1,time=t,z=t*speed,vz=speed,speed=speed,
               front_speed=speed,rear_speed=speed*(1.2 if 6<t<7 else 1),request=.8,
               setup='a.stp' if run<3 else 'b.stp',crash=int(run==5 and i==540)))
    rr=r.finish()
    parts=rr['rides']
    a,b=parts[0]['splits'][1][0],parts[0]['splits'][2][1]
    rows=benchmark.corner(parts,a,b)
    print([(key[0],n,t,v,spin) for key,n,t,v,spin in rows])
    assert [x[1] for x in rows]==[3,2]
    assert abs(rows[0][-1]-1)<.04
    assert abs(rows[0][2]-(b[1]-a[1])/30)<.001
    assert not benchmark.corner(parts,b,a)
    assert benchmark.corner(parts,parts[0]['splits'][0][0],b)[0][1]==3
    split=parts[0]['splits']
    assert not benchmark.corner([dict(parts[0],splits=split[:2]),dict(parts[0],splits=split[2:])],a,b)
    assert not benchmark.corner([dict(parts[0],splits=split[:2]+split[3:])],a,b)
    idx=performance.Index()
    result=idx.report(r,rr)
    with tempfile.TemporaryDirectory() as d:
        path=pathlib.Path(d)/'demo.apex'
        sessionfile.save(path,sessionfile.capture(r,rr,result,idx,{}, {},0))
        assert benchmark.corner(sessionfile.load(path)[0]['report']['rides'],a,b)==rows
    return r,rr,result

def loads(hz,stroke,fraction):
    r=record()
    for i in range(6*hz):
        t=i/hz
        brake=1<=t<3
        drive=4<=t
        r.add(f._replace(time=t,speed=35,vz=35,z=35*t,front_speed=35,rear_speed=35,
          travel=stroke,front_brake=.8*brake,request=.85*drive,
          fork_mm=100-brake*stroke[0]*fraction,shock_mm=70-drive*stroke[1]*fraction))
    rr=r.finish()
    assert rr['coverage']==[[1,1],[1,1]],rr['coverage']
    return [e['index'] for e in rr['events'] if e['index'] in (17,30)]

if __name__=='__main__':
    ride()
    for hz in (20,50,100):
        for stroke in [(90,45),(150,80)]:
            assert loads(hz,stroke,.51)==[17,30]
            assert loads(hz,stroke,.29)==[]
        print(hz,'Hz OK')
