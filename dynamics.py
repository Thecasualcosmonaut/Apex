"""Apex 2.0 • bounded signal windows, surface-specific event and pass summaries."""
from collections import defaultdict, Counter, deque
from statistics import median
from math import hypot, copysign

# Names describe physical directions. A garage save must confirm their encoding.
LABELS=['Drive grip review','Less engine braking','Front lift review','Less aggressive front brake',
'More fork end-stroke support','More shock compression damping','Less fork rebound damping',
'Less shock rebound damping','More fork rebound damping','More shock rebound damping',
'Drive review','More fork compression damping']
ISSUES=['Rear wheelspin','Rear slip on entry','Front lift','Front brake slip','Fork near limit',
        'Shock near limit','Fork packing','Shock packing','Fork oscillation','Shock oscillation',
        'Sustained TC cut','Rapid brake dive','Shift transient','Rear brake slip','Rear unloaded',
        'Abrupt throttle','Bump-related slip','Deep braking posture','Rear slip • unclear cause',
        'Drive slip • TC active','Fork extension','Shock extension']
REASON=[
'Excess slip with weaker drive. Reject if TC cuts increase or exit time worsens.',
'Entry slip away from shifts and rear braking. Reject if braking distance grows.',
'Lift under drive. Reject if exit acceleration drops.',
'Front underspeed under braking. Reject if stopping distance increases.',
'Repeated approach to the calibrated limit. Reject if braking grip deteriorates.',
'Shock reaches its limit under drive. Reject if bump grip deteriorates.',
'Fork loses extension over bumps. Reject if it starts oscillating.',
'Shock loses extension over bumps. Reject if it starts oscillating.',
'Repeated fork overshoot after unloading. Reject if it begins to pack.',
'Repeated shock overshoot after unloading. Reject if it begins to pack.',
'TC cuts with little measured slip and weak drive. Reject if slip or sector time rises.',
'Fast compression at brake onset. Reject if grip or entry stability deteriorates.']
def mad(x):
    m=median(x)
    return median(abs(n-m) for n in x)

class Phase:
    def __init__(self):
        self.name=self.candidate='Unclassified'
        self.since=self.braked=-100
        self.braking=False
        self.drive=False
    def update(self,f,old,dt):
        t=f.time
        lean=abs(f.lean)
        rate=(lean-abs(old.lean))/dt if old else 0
        self.drive=f.request>(.08 if self.drive else .15)
        br=f.front_brake>(.05 if self.braking else .1)
        if br and not self.braking:self.braked=t
        self.braking=br
        if br:
            name='Trail braking' if lean>12 and (rate>6 or (old and f.front_brake<old.front_brake)) else ('Brake onset' if t-self.braked<.38 else 'Braking')
        elif rate>12 and lean>5:name='Turn-in'
        elif self.drive and lean<12:name='Straight drive'
        elif self.drive and rate<-7:name='Exit'
        elif self.drive and lean>=12 and f.request>.25:name='Initial drive'
        elif lean>=18 and abs(rate)<9:name='Midcorner'
        else:name='Unclassified'
        if self.candidate!=name:self.since=t;self.candidate=name
        if t-self.since>=.065:self.name=name
        return self.name

class Damper:
    def __init__(self,front):
        self.front=front
        self.scale=12 if front else 6
        self.hist=defaultdict(lambda:[0.]*5)
        self.positions=Counter()
        self.recovery=deque(maxlen=80)
        self.reset()
    def reset(self):
        self.last=None
        self.start=None
        self.turns=deque(maxlen=4)
        self.direction=0
        self.low=self.high=None
        self.peaks=deque(maxlen=3)
        self.packing=self.bounce=-1
    def step(self,x,v,t,dt,phase,load,lean):
        # x is length, so extension is positive. Check shaft sign against length.
        prev=self.last
        self.last=x
        delta=(x-prev)/dt if prev is not None else 0
        if abs(delta)>2 and (abs(v)<1 or v*delta<0):v=delta
        self.hist[phase][sum(v>cut for cut in (-100,-5,5,100))]+=dt
        self.positions[round(x)]+=dt
        if prev is None:self.high=self.low=x;return v
        if self.start is not None:
            age=t-self.start
            if age>1.4 or abs(load-self.load)>.16 or abs(lean-self.lean)>10:
                self.start=None; self.peaks.clear();self.turns.clear()
            else:
                if x<self.low:self.low=x;self.tmin=t;self.half=None
                frac=(x-self.low)/max(1,self.high-self.low)
                if frac>=.5 and self.half is None:self.half=t-self.tmin
                if frac>=.9:
                    self.recovery.append((self.half,t-self.tmin,max(0,x-self.high)))
                    self.start=None
        if self.start is None:
            if v< -5:
                if self.direction!=-1:self.high=prev
                if self.high-x>=self.scale:
                    self.start=self.tmin=t;self.load=load;self.lean=lean
                    self.low=x;self.half=None
            else:self.high=x
        sign=1 if v>10 else -1 if v< -10 else 0
        if sign and self.direction and self.direction!=sign:
            self.turns.append((t,prev,load,lean))
            if sign==1:
                self.peaks.append((t,prev,load,lean))
                if len(self.peaks)==3:
                    a,b,c=self.peaks
                    if c[0]-a[0]<1.6 and min(a[1]-b[1],b[1]-c[1])>self.scale*.25 and all(abs(q[2]-load)<.1 and abs(q[3]-lean)<6 for q in (a,b)):
                        self.drift=a[1]-c[1];self.packing=t+.24
            if len(self.turns)==4:
                points=list(self.turns)
                if t-points[0][0]<1.1 and all(abs(q[2]-load)<.1 and abs(q[3]-lean)<6 for q in points):
                    swings=[abs(a[1]-b[1]) for a,b in zip(points,points[1:])]
                    if min(swings)>self.scale*.65 and swings[-1]<swings[0] and t>self.packing:
                        self.swing=min(swings);self.bounce=t+.24
        if sign:self.direction=sign
        return v
    def summary(self):
        result=[]
        for phase,bins in sorted(self.hist.items(),key=lambda x:-sum(x[1])):
            if sum(bins)>.25:
                result.append(phase+'    '+' / '.join(f'{100*x/sum(bins):.0f}' for x in bins))
        if self.recovery:
            result.insert(0,'Median recovery   50%% %.0f ms    90%% %.0f ms    overshoot %.1f mm' % (1000*median(x[0] for x in self.recovery),1000*median(x[1] for x in self.recovery),median(x[2] for x in self.recovery)))
        return result

def compatible(a,b):
    return (a['gear']==b['gear'] and abs(a['v']-b['v'])<max(3,.08*a['v'])
        and abs(a['lean']-b['lean'])<10 and abs(a['request']-b['request'])<.18
        and abs(a['fuel']-b['fuel'])<4 and abs(a['temp']-b['temp'])<14
        and a['weather']==b['weather'] and (a['track_temp'] is None or b['track_temp'] is None or abs(a['track_temp']-b['track_temp'])<8))

class Course:
    """Store sparse oriented timing gates, never lap traces. Each traversal ends
    at a repeatable downstream gate. Reject ambiguous or reversed approaches."""
    def __init__(self,reference=None):
        self.gates=list(reference or ())
        self.bins=defaultdict(list)
        for i,g in enumerate(self.gates):self.bins[self.cell(g[0],g[1])].append(i)
        self.passes=deque(maxlen=3000)
        self.reset()
    def cell(self,x,z):return (int(x//30),int(z//30))
    def reset(self):
        self.serial=getattr(self,"serial",0)+1
        self.cur=None; self.last=None;self.distance=0
    def update(self,f,dt,phase):
        speed=hypot(f.vx,f.vz)
        if speed<4:return
        x,z=f.x,f.z
        ux,uz=f.vx/speed,f.vz/speed
        if self.last:
            dx,dz=x-self.last[0],z-self.last[1]
            if hypot(dx,dz)>max(12,3*dt*speed) or dx*ux+dz*uz< -1:self.reset()
            else:self.distance+=hypot(dx,dz)
        cell=self.cell(x,z)
        candidate=[]
        if self.last:
            for i in range(cell[0]-1,cell[0]+2):
                for j in range(cell[1]-1,cell[1]+2):
                    for k in self.bins.get((i,j),()):
                        gx,gz,ax,az,pos,gy=self.gates[k]
                        if ux*ax+uz*az<.78 or abs(f.y-gy)>6:continue
                        if 0<=pos<=1 and 0<=f.pos<=1 and .025<abs(f.pos-pos)<.975:continue
                        lateral=abs((x-gx)*az-(z-gz)*ax)
                        before=(self.last[0]-gx)*ax+(self.last[1]-gz)*az
                        now=(x-gx)*ax+(z-gz)*az
                        if lateral<13 and (before<0<=now or (before==0 and now>0 and self.cur is None)):
                            candidate.append((k,f.time-dt*now/(now-before)))
        self.last=(x,z)
        if len(candidate)>1:self.reset();return
        if candidate:
            k,t=candidate[0]
            if self.cur and (self.distance<35 or k==self.cur['id']):return
        elif (not self.gates or self.distance>=110) and len(self.gates)<500:
            if any(hypot(x-g[0],z-g[1])<42 and ux*g[2]+uz*g[3]>.65 for g in self.gates):return
            k=len(self.gates);t=f.time
            self.gates.append((x,z,ux,uz,f.pos,f.y));self.bins[cell].append(k)
        else:
            if self.cur:
                self.cur['phases'].add(phase)
                self.cur['brake'] |= f.front_brake>.2
            return
        if self.cur and 35<=self.distance<=175 and t>self.cur['start']:
            self.cur.update(end=k,elapsed=t-self.cur['start'],gain=f.speed-self.cur['v'])
            self.passes.append(self.cur)
        self.distance=0
        self.cur=dict(id=k,start=t,serial=self.serial,wheelspin=0.,gear=f.gear,v=f.speed,lean=f.lean,request=f.request,
          temp=f.rear_mid,fuel=f.fuel,weather=f.weather,track_temp=f.track_temp,
          phases={phase},hits=set(),conflicts=set(),brake=False)
    def summarize(self):
        rows=list(self.passes)
        for j,p in enumerate(rows):
            q=p
            if not p['brake']:
                for other in rows[j+1:j+11]:
                    if other['id']!=q['end'] or abs(q['start']+q['elapsed']-other['start'])>.02 or other['brake']:break
                    q=other
            p['window']=q['start']+q['elapsed']-p['start']
            p['until']=q['end']
        return rows

def rank(rows):
    candidates=[]
    groups=defaultdict(list)
    for p in rows:groups[(p['id'],p['end'],p['until'])].append(p)
    for key,passes in groups.items():
        for issue,phase in set().union(*(p['hits'] for p in passes)):
            if phase=='Unclassified' or (issue not in AVAILABLE and issue not in (0,2,16)):continue
            matches=[]
            for anchor in passes:
                if (issue,phase) not in anchor['hits']:continue
                matched=[p for p in passes if phase in p['phases'] and compatible(anchor,p)]
                bad=[p for p in matched if (issue,phase) in p['hits']]
                good=[p for p in matched if not any(i==issue for i,_ in p['hits'])]
                if len(bad)>=2 and len(good)>=2:matches.append((bad,good))
            if not matches:continue
            bad,good=max(matches,key=lambda pair:min(map(len,pair)))
            loss=median(p['window'] for p in bad)-median(p['window'] for p in good)
            threshold=max(.03,1.5*mad([p['window'] for p in good]))
            if issue in (0,2,16) and median(p['gain'] for p in bad)>=median(p['gain'] for p in good)-.2:continue
            if loss<=threshold:continue
            candidates.append(dict(issue=issue,phase=phase,gate=key[0],end=key[1],until=key[2],
                affected=len(bad),total=len(bad)+len(good),loss=loss,
                matched_starts={p['start'] for p in bad},spread=mad([p['window'] for p in good]),_bad=bad,noise=threshold,confounded=sum(issue in p.get('conflicts',()) for p in bad)/len(bad),score=loss*len(bad)/(len(bad)+len(good))))
    return sorted(candidates,key=lambda x:(-x['score'],x['issue'],x['gate']))

# Available physical adjustments only. No TC or anti-wheelie on this bike.
AVAILABLE=(1,3,4,5,6,7,8,9,11,17,22,23,24,25,26,27,28,29,30)
ISSUES.extend(['Front impact with stroke left','Rear impact with stroke left','Fork stops short under braking','Top gear near limiter','Weak top gear drive','Rear slip on bumps'])
LABELS.extend(['']*(22-len(LABELS))+['Less fork compression damping','Less shock compression damping','Less fork end-stroke support','Taller final drive','Shorter final drive','Less rear compression damping'])
REASON.extend(['']*(22-len(REASON))+[
'Sharp front impact with stroke available. Check travel and braking support after the trial.',
'Sharp rear impact with stroke available. Compare exit grip after the trial.',
'Under heavy braking the fork stays far from its calibrated limit. Check spring and preload first.',
'Top gear runs near the limiter at full throttle. Verify speed before braking.',
'Top gear acceleration stays low below the shift range. Compare drive and top speed.',
'Repeated wheelspin coincides with bumps. Check drive grip and bottoming after the trial.'])
ISSUES.extend(['Steering oscillation','Rear impact near limit','Sustained rear squat'])
LABELS.extend(['More steering damping','More rear high-speed compression','More rear preload'])
REASON[17]='Persistent brake dive under steady load. Check front sag and entry grip.'
REASON.extend(['Repeated steering reversals at speed. Recheck turn-in effort.',
'Fast shock compression reaches the calibrated limit. Check bump grip.',
'The shock stays deep in its travel under steady drive. Check sag and exit grip.'])
REASON[0]='Taller gearing can reduce drive torque. Compare exit grip and acceleration.'
REASON[2]='Taller gearing may reduce lift. Check for a crest or a throttle spike first.'
REASON[16]='A rear impact coincided with drive slip. Check bump grip and remaining travel.'
ISSUES[0]='Rear wheelspin'
ISSUES[19]='Uncalibrated drive slip'
HINT={0:'Check drive, tire heat and rear support',2:'Check crest, throttle ramp and pitch',12:'Check downshift and clutch release',13:'Check rear brake input',14:'Check braking load transfer',15:'Smooth the initial throttle ramp',16:'Check shock recovery over bumps',17:'Check spring support and sag',18:'Check rear unloading and clutch',19:'Need low-torque wheel reference',20:'Fork unloading',21:'Rear unloading'}
import coach
from channels import Sense
from adapt import Segments
class Surface:
    def __init__(self,limits,ref=None):
        self.segments=Segments()
        self.sense=Sense()
        self.lines=deque(maxlen=12000)
        self.ranges={}
        self.status={}
        self.anchor=None
        self.gears=self.limiter=self.shift_rpm=0
        self.limits=limits
        self.phase=Phase()
        self.course=Course(ref)
        from insights import Monitor
        self.monitor=Monitor()
        from adviser import Samples
        self.samples=Samples()
        self.quality={}
        self.profile=coach.Profile();self.targets=(None,None)
        self.n=0;self.moving=0
        self.last=None
        self.events=[]
        self.active={}
        self.dampers=[Damper(True),Damper(False)]
        self.buckets=defaultdict(lambda:deque(maxlen=60))
        self.refs=[None,None]
        self.coverage=[[0,0],[0,0]]
        self.fork_hist=Counter();self.shock_hist=Counter()
        self.full=[None,None]
        self.reset()
    def reset(self):
        for i in list(self.active):self.close(i)
        self.exposure=[[0.,0.],[0.,0.]]
        self.course.reset()
        self.segments.split()
        self.anchor=None
        for d in self.dampers:d.reset()
        self.steering=deque(maxlen=5);self.wobble=-1
        self.shift=self.bump=self.snap=self.swap=self.shock_impact=-100
        self.phase=Phase()
        self.old=None
    def close(self,i):
        e=self.active.pop(i)
        duration=e['end']-e['start']
        if duration+1e-8<({17:.35,29:.04,30:.5,22:.06,23:.06,24:.45,25:.45,26:1.2}.get(i,.13999)):return
        e.update(duration=duration,issue=ISSUES[i],index=i)
        sector=e.pop('sector')
        if sector is not None:
            sector['hits'].add((i,e['phase']))
            if e['shift'] or e['swap'] or (e['bump'] and i not in (6,7,22,23,29)):sector['conflicts'].add(i)
            e['gate']=sector['id'];e['pass_start']=sector['start']
        for row in reversed(self.segments.rows):
            if row['start']+row['seconds']<=e['start']:break
            overlap=min(row['start']+row['seconds'],e['end'])-max(row['start'],e['start'])
            if overlap>0:row['hits'][i]=row['hits'].get(i,0)+overlap
        self.events.append(e)
    def process(self,f,dt,dist=0,seg=0,lap=0):
        t=f.time
        if self.last is not None and abs(t-self.last)>.0005:self.reset()
        self.last=t+dt
        self.n+=1
        self.samples.feed(f,dt,self.limiter)
        if f.speed<10 or f.gear<1 or abs(f.lean)>67:
            if self.old:self.reset()
            return
        if f.speed>=15:self.moving+=dt;self.monitor.feed(f,dt)
        old=self.old
        step=max(.001,t-old.time) if old else dt
        self.sense.update(f,old,step)
        # Per-channel bounds, latest categorical value. Never retain a trace.
        for key,value in zip(f._fields,f):
            if isinstance(value,(int,float)):
                span=self.ranges.get(key)
                if span is None:self.ranges[key]=[value,value]
                elif value<span[0]:span[0]=value
                elif value>span[1]:span[1]=value
            elif isinstance(value,tuple):
                for j,v in enumerate(value):
                    span=self.ranges.setdefault((key,j),[v,v])
                    if v<span[0]:span[0]=v
                    if v>span[1]:span[1]=v
            elif value is not None:self.status[key]=value
        pt=(f.x,f.z)
        if self.anchor is None or (old and hypot(f.x-old.x,f.z-old.z)>max(12,3*step*f.speed)):
            self.anchor=pt
        elif hypot(pt[0]-self.anchor[0],pt[1]-self.anchor[1])>=6:
            self.lines.append((self.anchor,pt))
            self.anchor=pt
        name=self.phase.update(f,old,step)
        self.course.update(f,step,name)
        if old:
            if f.gear!=old.gear or f.clutch>.15:self.shift=t
            if (f.request-old.request)/step>3:self.snap=t
            if old.lean*f.lean<0 and abs(f.rollrate)>12:self.swap=t
        brake=f.front_brake
        drive=f.request>.4 and max(brake,f.rear_brake)<.06
        both=min(f.front_contact,f.rear_contact)>0
        load=f.request-brake
        a,b=[d.step(x,v,t,step,name,load,f.lean) for d,x,v in zip(self.dampers,(f.fork_mm,f.shock_mm),(f.fv,f.rv))]
        if max(abs(a),abs(b))>230 and abs(f.ay)>1.15:self.bump=t
        if b< -100 and abs(f.ay)>1.15:self.shock_impact=t
        # Rolling radius residual relative to unpowered observations in a lean band.
        bucket=int(abs(f.lean)//10)
        ratio=f.rear_speed/f.speed
        front=f.front_speed/f.speed
        cal=self.buckets[bucket]
        if both and max(brake,f.rear_brake)<.03 and f.request<.15 and abs(f.az)<.14 and .91<ratio<1.11 and t-self.shift>.4:
            cal.append(ratio)
        known=len(cal)>=12
        slip=ratio/(median(cal) if known else 1)-1
        fork,shock=self.limits
        if f.front_contact==0:self.full[0]=max(self.full[0] or 0,f.fork_mm)
        if f.rear_contact==0:self.full[1]=max(self.full[1] or 0,f.shock_mm)
        if both and max(brake,f.rear_brake)<.1 and f.request<.25 and abs(f.az)<.16 and abs(f.lean)<12:
            for j,(hist,value,rate) in enumerate(((self.fork_hist,f.fork_mm,a),(self.shock_hist,f.shock_mm,b))):
                if abs(rate)>=20 or not 0<value<1500:continue
                hist[round(value)]+=dt
                center=hist.most_common(1)[0][0]
                band=range(center-2,center+3)
                weight=sum(hist[k] for k in band)
                if weight>=.5-1e-8:self.refs[j]=sum(k*hist[k] for k in band)/weight
        ref,refrear=self.refs
        front_stroke,rear_stroke=f.travel or (0,0)
        dive=55*front_stroke/120 if front_stroke and 70<=front_stroke<=200 else 55
        squat=20*rear_stroke/60 if rear_stroke and 25<=rear_stroke<=120 else 20
        braking=both and brake>.45 and name=='Braking'
        driving=both and drive and f.request>.65 and abs(b)<15 and abs(f.lean)<25
        # Count distinct sustained windows with and without an axle reference.
        for j,(eligible,dwell) in enumerate(((braking,.35),(driving,.5))):
            for col,valid in enumerate((eligible,eligible and self.refs[j] is not None)):
                prev=self.exposure[j][col]
                self.exposure[j][col]=prev+dt if valid else 0.
                if prev<dwell-1e-8<=self.exposure[j][col]:self.coverage[j][col]+=1
        episode=self.segments.feed(f,dt,a,b,slip,ref,refrear)
        flags={}
        if both and drive and slip>.115 and .89<front<1.12:
            i=12 if t-self.shift<.32 else 16 if t-self.bump<.32 else 15 if t-self.snap<.32 else 0
            if self.course.cur:self.course.cur["wheelspin"]+=dt
            flags[i]=(100*slip,'% slip')
        if drive and not f.front_contact and f.rear_contact:flags[2]=(abs(f.pitch),'° pitch')
        if f.request<.06 and f.front_contact and brake>.1:
            if not f.rear_contact:flags[14]=(brake*100,'% front brake')
            elif slip<-.10:
                i=12 if t-self.shift<.4 or f.clutch>.1 else 13 if f.rear_brake>.04 or f.rear_pressure>50 else 14 if (b>75 or (self.full[1] and f.shock_mm>self.full[1]-3)) else 1 if known and front>.91 and f.rpm>2500 and f.eb>=0 else 18
                flags[i]=(-100*slip,'% rear deficit')
        if both and brake>.5 and front<.85:flags[3]=((1-front)*100,'% front deficit')
        if brake>.45 and both:
            if fork is not None and f.fork_mm<=fork:flags[4]=(fork-f.fork_mm,' mm inside limit')
            elif name=='Brake onset' and a< -130:flags[11]=(-a,' mm/s')
            elif ref and ref-f.fork_mm>dive and name=='Braking':flags[17]=(ref-f.fork_mm,' mm dive')
        if both and drive and shock is not None and f.shock_mm<=shock:
            if b< -80:flags[29]=(-b,' mm/s')
            else:flags[5]=(shock-f.shock_mm,' mm inside limit')
        if driving and refrear and 5 not in flags and 29 not in flags:
            if refrear-f.shock_mm>squat:flags[30]=(refrear-f.shock_mm,' mm squat')
        if both and f.speed>30 and abs(f.lean)<12 and abs(f.rollrate)<20:
            if abs(f.steer)>.7 and (not self.steering or self.steering[-1][1]*f.steer<0):
                self.steering.append((t,f.steer))
                if len(self.steering)==5 and .12<t-self.steering[0][0]<.55:self.wobble=t+.24
            if t<self.wobble:flags[28]=(max(abs(x[1]) for x in self.steering),'° steering')
        else:self.steering.clear();self.wobble=-1
        if both and abs(f.ay)>1.65 and abs(f.lean)<45 and t-self.shift>.4:
            if fork is not None and f.fork_mm-fork>18 and a< -95:flags[22]=(-a,' mm/s')
            if shock is not None and f.shock_mm-shock>10 and b< -65:flags[23]=(-b,' mm/s')
        if both and fork is not None and f.front_brake>.88 and name=='Braking' and f.fork_mm-fork>30 and abs(a)<20 and abs(f.lean)<15 and f.az<-.65:
            flags[24]=(f.fork_mm-fork,' mm reserve')
        if both and self.gears and f.gear==self.gears and f.request>.96 and f.throttle>.90 and abs(f.lean)<10 and t-self.shift>1 and abs(slip)<.06 and not f.clutch:
            if self.limiter and f.rpm>=.985*self.limiter:flags[25]=(f.rpm,' rpm')
            elif self.shift_rpm and .6*self.shift_rpm<f.rpm<.82*self.shift_rpm and 0<f.az<.10 and f.speed>50:flags[26]=(f.rpm,' rpm')
        for j,d in enumerate(self.dampers):
            if both and t<d.packing:flags[6+j]=(d.drift,' mm drift')
            elif both and t<d.bounce and t-self.bump>.15:flags[8+j]=(d.swing,' mm swing')
        coach.sample(self.course.cur,f,dt,old,flags)
        self.profile.take(f,dt,old,step,a,b,slip,known,self.targets)
        if f.speed>=15:
            totals=self.quality.setdefault(lap,[0.,0.])
            totals[0]+=dt
            if flags:totals[1]+=dt
        for i in list(self.active):
            if i not in flags:self.close(i)
        for i,(v,unit) in flags.items():
            if i not in self.active:
                self.active[i]=dict(episode=episode["start"],limit=fork if i==4 else shock if i==5 else None,position=f.pos,dist=dist,seg=seg,point=(f.x,f.z),heading=(f.vx/f.speed,f.vz/f.speed),tread=(median((f.front_left,f.front_mid,f.front_right)),median((f.rear_left,f.rear_mid,f.rear_right))),start=t,phase=name,sector=self.course.cur,peak=v,unit=unit,
                    lean=f.lean,gear=f.gear,requested=f.request,delivered=f.throttle,shift=t-self.shift<.4,
                    shock_impact=t-self.shock_impact<.32,bump=t-self.bump<.32,swap=t-self.swap<.3,eb_active=bool(f.ecu&2),calibrated=known)
            if i in (17,30):self.active[i].setdefault("trigger",dive if i==17 else squat)
            e=self.active[i];e['peak']=max(e['peak'],v);e['end']=t+dt
        self.old=f
    def report(self):
        for i in list(self.active):self.close(i)
        rows=self.course.summarize()
        findings=rank(rows)
        cost=objective(findings,rows)
        for finding in findings:
            if finding['issue']==1:
                lo,hi=self.ranges.get('eb',(-1,-1))
                finding['eb']=lo if lo==hi else -1
        diagnostic=[]
        # Reduce session ranges to what matters for interpreting the run.
        context=[]
        if self.ranges:
            def pair(k):
                a,b=self.ranges[k]
                return f'{a:.0f}–{b:.0f}'
            context.append('Engine '+pair('engine_temp')+' °C    /    Coolant '+pair('water')+' °C    /    Peak '+str(self.ranges['rpm'][1])+' rpm')
            for end in ('front','rear'):
                context.append(end.title()+' tread °C    /    '+'    '.join(k.title()+' '+pair(end+'_'+k) for k in ('left','mid','right')))
            context.append('Peak brake pressure    /    Front %.0f    Rear %.0f kPa' % (self.ranges['front_pressure'][1],self.ranges['rear_pressure'][1]))
        
        for i,d in enumerate(self.dampers):
            title=('Fork','Shock')[i]
            travel=self.old.travel[i] if self.old and self.old.travel else None
            if d.positions:
                total=sum(d.positions.values())
                tail=0
                for x,w in sorted(d.positions.items()):
                    tail+=w
                    if tail>=.05*total:break
                title+=f'   •   5th percentile length {x} mm'
                if self.limits[i] is not None:title+=f'   •   reserve {x-self.limits[i]:.1f} mm'
                if travel:title+=f'   •   nominal stroke {travel:.0f} mm'
            diagnostic.extend([title]+d.summary()+[''])
        return dict(episodes=list(self.segments.rows),live_eb=self.ranges['eb'][0] if 'eb' in self.ranges and self.ranges['eb'][0]==self.ranges['eb'][1] else -1,samples=self.n,moving_s=self.moving,events=sorted(self.events,key=lambda e:e['start']),
           context=context,cost=cost,lines=list(self.lines),signs=self.sense.signs(),passes=rows,findings=findings,diagnostic=diagnostic,gates=self.course.gates)

def objective(findings,rows):
    """Attribute each instant to the strongest overlapping supported loss rate."""
    if not rows:return None
    # A segment is scored only when repeated with similar entries.
    groups=defaultdict(list)
    for p in rows:groups[p['id'],p['end']].append(p)
    covered=sum(p['elapsed'] for group in groups.values() if len(group)>=4
                for p in group if sum(compatible(p,q) for q in group)>=4)
    if not covered:return None
    if not findings:
        return None if any(p['hits'] for p in rows) else 0.
    edges=[]
    for j,f in enumerate(findings):
        for p in f.pop('_bad'):
            edges.extend([(p['start'],1,j,f['loss']/p['window']),
                          (p['start']+p['window'],0,j,0)])
        f['score']=0.
    active={};last=0
    for now,on,j,rate in sorted(edges):
        if active:
            k=max(active,key=active.get)
            findings[k]['score']+=active[k]*(now-last)
        if on:active[j]=min(1.,rate)
        else:active.pop(j,None)
        last=now
    # Denominator includes every eligible timed section, including uneventful ones.
    duration=sum(p['elapsed'] for p in rows)
    for f in findings:f['score']*=60/duration
    findings.sort(key=lambda f:-f['score'])
    return sum(f['score'] for f in findings)
