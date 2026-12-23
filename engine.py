"""GP Bikes v12 data, carried in the Apex bridge envelope."""
from collections import deque
import statistics, math, struct, hashlib
from pathlib import Path
from datetime import datetime
from collections import namedtuple

Frame = namedtuple('Frame','run time pos setup bike track rpm gear speed lean throttle front_brake rear_brake front_speed rear_speed front_contact rear_contact crash pit fork_mm shock_mm front_left front_mid front_right rear_left rear_mid rear_right tc eb aw x y z vx vy vz ax ay az yaw pitch yawrate pitchrate rollrate pitchrel leanrel fv rv steer request clutch front_pressure rear_pressure torque ecu rider travel weather track_temp fuel engine_temp water speedo rot mode mapping')
HEADER=struct.Struct('<4sIff100s100s100s')
DATA=struct.Struct('<iffi32f i8f ii9f ii4siiiif')
assert DATA.size==256
from selector import Selector
from timing import Timing
from dynamics import Surface,LABELS,ISSUES,AVAILABLE,REASON,HINT,mad
def decode(packet,metadata=None):
    if len(packet)!=572 or packet[:4]!=b'GPB1': return
    _,run,t,pos,*names=HEADER.unpack_from(packet)
    names=[s.split(b'\0')[0].decode('cp1252','replace') for s in names]
    d=DATA.unpack_from(packet,316)
    v=math.hypot(*d[9:12])
    if not all(math.isfinite(x) for x in (t,pos,*[a for a in d if isinstance(a,float)])):return
    if not (0<=v<200 and all(-.01<=x<=1.01 for x in d[39:42]) and d[36] in (0,1) and d[56] in (0,1)):return
    return Frame(run,t,pos,*names,d[0],d[3],v,d[26],*d[39:42],*d[43:47],d[36],d[56],1000*d[32],1000*d[33],*d[47:53],*d[59:62],*d[6:15],*d[24:26],*d[27:32],1000*d[34],1000*d[35],d[37],d[38],d[42],*d[53:56],d[62],d[63],* (metadata or (None,None,None)),d[4],d[1],d[2],d[5],d[15:24],d[57],d[58][:3])

def clock(seconds):
    m,ms=divmod(round(1000*seconds),60000)
    return f'{m:02d}:{ms/1000:06.3f}'

Identity=namedtuple('Identity','run bike track')
class Session:
    # Each frame represents [t, next_t). Hold two seconds back so a crash
    # can remove those intervals before they enter any metric or baseline.
    def __init__(self,limits=(None,None),roads=None,ref=None):
        self.ref=ref
        self.motor=(0,0,0)
        self.timing=Timing()
        self.excluded=0
        self.total=0
        self.limits=limits
        self.roads=frozenset(roads or ())
        self.first=self.prev=None
        self.pending=deque()
        self.surfaces={}
        self.distance={}
        self.cool=-1
        self.last_dt=0
        self.crashes=[]
        self.empty=Surface(limits)
    def accept(self,f,dt,dist,seg):
        if dt<=0:return
        touching={f.front_contact,f.rear_contact}-{0}
        if not touching or min(touching)<0:return
        if self.roads:
            if not touching<=self.roads:return
            key=0
        elif len(touching)==1:key=next(iter(touching))
        else:return
        if key not in self.surfaces:
            self.surfaces[key]=Surface(self.limits,self.ref)
            self.distance[key]=0
        if f.front_contact==f.rear_contact and f.speed>=15:
            self.distance[key]+=dt*f.speed
        self.surfaces[key].gears,self.surfaces[key].limiter,self.surfaces[key].shift_rpm=self.motor
        # Delayed samples can belong to the lap immediately before a crossing.
        marks=self.timing.marks
        lap=len(marks)
        while lap and marks[lap-1]['time']>f.time:lap-=1
        self.surfaces[key].targets=getattr(self,"targets",(None,None))
        self.surfaces[key].process(f,dt,dist,seg,lap)
    @property
    def road(self):
        return max(self.distance,key=self.distance.get,default=None)
    @property
    def selected(self):
        return self.surfaces.get(self.road,self.empty)
    @property
    def moving(self):return self.selected.moving
    @property
    def n(self):return self.selected.n
    @property
    def road_ids(self):return self.roads or ({self.road} if self.road is not None else set())
    def feed(self,f):
        if self.first is None:self.first=Identity(f.run,f.bike,f.track)
        if self.prev and f.time<=self.prev.time and not (f.crash and f.time==self.prev.time):return False
        if self.prev:
            dt=f.time-self.prev.time
            self.total+=dt
            self.last_dt=dt if dt<=.15 else 0
            if self.last_dt and self.prev.time>=self.cool:
                self.pending.append((self.prev,f.time,self.timing.dist,self.timing.segment))
        cutoff=f.time-2
        while self.pending and self.pending[0][1]<=cutoff:
            x,end,dist,seg=self.pending.popleft()
            self.accept(x,end-x.time,dist,seg)
        if f.crash:
            if not self.prev or not self.prev.crash:self.crashes.append(f.time)
            if self.pending and self.pending[0][0].time<cutoff:
                x,_,dist,seg=self.pending[0]
                self.accept(x,cutoff-x.time,dist,seg)
            self.pending.clear()
        if f.crash or f.pit:
            self.cool=f.time+3
        self.timing.tick(f,self.prev)
        self.prev=f
        return True
    def drain(self):
        while self.pending:
            x,end,dist,seg=self.pending.popleft()
            self.accept(x,end-x.time,dist,seg)
    def finalize(self):
        self.drain()
        if self.prev and self.last_dt and self.prev.time>=self.cool:
            self.accept(self.prev,self.last_dt,self.timing.dist,self.timing.segment)
            self.last_dt=0
    def report(self):
        self.finalize()
        r=self.selected.report()
        r['line']=self.timing.locate(r['events'])
        r['roads']=sorted(self.road_ids)
        r["excluded"]=max(0,self.total-self.moving)
        return r


def digest(data):return hashlib.sha256(data).hexdigest()

def bike(data):
    if len(data)!=244 or data[:6]!=bytes.fromhex('c85393451601'):
        raise ValueError('Unsupported setup format. Expected a 244-byte GP Bikes file.')
    return data[6:38].split(b'\0')[0].decode('cp1252')

def differences(base,other):
    if bike(base)!=bike(other) or base[:40]!=other[:40]:
        raise ValueError('Different bike or setup header.')
    return {i:(int.from_bytes(base[i:i+4],'little'),int.from_bytes(other[i:i+4],'little'))
            for i in range(40,244,4) if base[i:i+4]!=other[i:i+4]}

def logical_count(base,other):
    diff=differences(base,other)
    paired=bool(bike(base)==BMW_ID and {60,64}<=diff.keys() and
        diff[60][1]-diff[60][0]==diff[64][1]-diff[64][0] and
        all(0<=v<=6 for k in (60,64) for v in diff[k]))
    return len(diff)-int(paired)

def plan(base,variants,rank,cap):
    if not 1<=cap<=3:raise ValueError('Limit must be 1 to 3')
    chosen=[]
    data=bytearray(base)
    seen=set()
    for i in dict.fromkeys(rank):
        if i not in variants:continue
        diff=differences(base,variants[i])
        if logical_count(base,variants[i])!=1:raise ValueError('Invalid field mapping.')
        if seen.intersection(diff):continue
        seen.update(diff)
        for k in diff:data[k:k+4]=variants[i][k:k+4]
        chosen.append(i)
        if len(chosen)>=cap:break
    return bytes(data),chosen

def leaf(name):
    return name.strip().strip('"').replace(chr(92),'/').rstrip('/').split('/')[-1].strip()

def filename(name):
    key=leaf(name).casefold()
    return key[:-4].strip() if key.endswith('.stp') else key

def bike_key(name):
    key=leaf(name).casefold()
    return key.removesuffix('.pkz')

def warning(f,path,model):
    if bike_key(f.bike) and bike_key(f.bike)!=bike_key(model):
        return f'Bike mismatch   ·   GP Bikes: {f.bike}   /   File: {model}'
    if filename(f.setup) and filename(f.setup)!=filename(Path(path).name):
        return f'Setup mismatch   ·   GP Bikes: {leaf(f.setup)}   /   Apex: {Path(path).name}'
    return ''

def still_available(path,base):
    try:return read_setup(path)==base
    except (ValueError,OSError):return False

def read_setup(path):
    path=Path(path)
    if not path.is_file() or not 0<path.stat().st_size<=2000000:raise ValueError('Select a nonempty setup under 2 MB.')
    return path.read_bytes()

BMW_ID='BSB23_BMW_M1000RR_23'
from garage import recommend, supported,evidence
class Recording:
    def __init__(self,comparison,path,cap,limits,trial=None,roads=None,model=None,reverse=False):
        from adviser import defaults
        self.scope=defaults()
        self.net=model or Selector()
        self.auto=not path
        self.path=Path(path) if path else None
        self.base=read_setup(path) if path else None
        self.model=bike(self.base) if self.base else ''
        self.live_setup=''
        self.lookup_status='Waiting for live setup' 
        self.reverse=reverse
        if self.path and self.path.suffix.lower()!='.stp':raise ValueError('Select an .stp setup.')
        self.conflicting_bike=False
        self.altpath=trial
        self.trial=read_setup(trial) if trial else None
        self.laps={}
        self.dirty=True # skip first partial lap
        self.rejected=''
        if not 1<=cap<=3:raise ValueError('Invalid adjustment limit')
        if self.trial:
            if not self.base:raise ValueError("Wait for the live setup before starting A/B.")
            if not 1<=logical_count(self.base,self.trial)<=cap:
                raise ValueError('A/B file must change 1 to the selected limit of fields.')
        self.cap=cap
        self.session=Session(limits,roads,comparison.get('gates') if trial and isinstance(comparison,dict) else None)
        self.tag=datetime.now().strftime('A%y%m%d%H%M%S%f')
        self.comparison=comparison if isinstance(comparison,dict) else {}
        self.closed=False
        self.lap_surfaces=set()
        self.lap_info={}
        self.parts=[];self.compounds=["Auto","Auto"]
        self.targets=None;self.sag=[None,None]
        self.rows=0
        self.track=''
        self.reported_setup=''
        self.conflict=''
        self.skips={}
        self.inferred=0
        self.confirmed=False
        self.live_name=self.stopped=''
    def restart(self):
        if self.auto:
            self.path=self.base=None
            self.live_setup=self.model=''
        old=self.session
        if old.first:
            self.session=Session(old.limits,old.roads,old.ref)
            self.session.motor=old.motor
        self.track=self.reported_setup=self.conflict=self.live_name=''
        self.laps.clear();self.lap_info.clear();self.lap_surfaces.clear()
        self.dirty=True;self.confirmed=False
    def bind(self,path,data):
        if not self.auto or self.base is not None or self.stopped or self.conflicting_bike:return
        if not self.confirmed or filename(path.name)!=self.reported_setup or bike_key(bike(data))!=bike_key(self.model):return
        self.path=path;self.base=data;self.model=bike(data)
        self.rejected=self.conflict=''
        from insights import targets_for
        self.session.targets=targets_for(self)
    def match(self,path,allow_alias=False):
        path=Path(path)
        if path.suffix.casefold()!='.stp' or (not allow_alias and filename(path.name)!=self.reported_setup):
            raise ValueError('Select the file reported by GP Bikes: '+self.live_name)
        base=read_setup(path)
        if self.model and bike_key(bike(base))!=bike_key(self.model):raise ValueError('Choose a setup for '+self.model)
        self.path,self.base,self.conflict=path,base,''
        self.model=bike(base)
        self.rejected=''


    def add(self,f):
        bike_id=bike_key(f.bike)
        setup=filename(f.setup)
        track=f.track.strip()
        first=self.session.first
        self.rows+=1
        if self.stopped:return
        if first and not self.trial and (not track or not self.track or track.casefold()==self.track.casefold()) and (not bike_id or not self.model or bike_id==bike_key(self.model)):
            import benchmark
            changed=setup and self.reported_setup and setup!=self.reported_setup
            if benchmark.boundary(self.session.prev,f) or (changed and (self.auto or f.speed<3)):
                benchmark.close(self)
                self.restart()
                first=None
        if first and first.run!=f.run:
            if self.session.moving>=5:
                self.stopped='New outing detected. Analysis ends at the previous outing.'
                self.rejected=self.stopped
                return
            self.restart()
            first=None
        if self.session.prev and f.time<=self.session.prev.time and not (f.crash and f.time==self.session.prev.time):
            return
        wrong=bike_id and self.model and bike_id!=bike_key(self.model)
        track_change=track and self.track and track.casefold()!=self.track.casefold()
        setup_change=setup and self.reported_setup and setup!=self.reported_setup
        if wrong or track_change or setup_change:
            if self.session.moving<3 or (self.path and self.conflict and setup==filename(self.path.name) and not wrong):
                self.restart()
                first=None
                if wrong and not self.auto:
                    self.rejected=warning(f,self.path,self.model)
                    self.conflicting_bike=True
                    return
            else:
                if wrong:reason=warning(f,self.path,self.model)
                elif track_change:reason=f'Track changed from {self.track} to {track}.'
                else:reason=f'Setup changed from {self.live_name} to {leaf(f.setup)}.'
                self.rejected=self.stopped=reason+' Start a fresh run for the new selection.'
                self.conflicting_bike=True
                return
        if self.conflicting_bike and not bike_id:return
        self.conflicting_bike=False
        if track:self.track=track
        if bike_id:
            self.confirmed=True
            if not self.model:self.model=leaf(f.bike)
        if setup:
            self.reported_setup=setup
            self.live_name=leaf(f.setup)
            self.live_setup=f.setup
            if not self.auto:self.conflict=warning(f,self.path,self.model)
        self.rejected=self.conflict
        if not setup or not bike_id:self.inferred+=1
        normalized=f._replace(bike=self.model,setup=self.path.name if self.path else self.live_name,track=first.track if first else self.track)
        if self.session.prev and f.time-self.session.prev.time>.15:self.dirty=True
        if not self.session.surfaces or not getattr(self.session,"targets",None) or setup and setup!=getattr(self,'temp_setup',''):
            self.temp_setup=setup
            import insights
            self.session.targets=insights.targets_for(self)
            last=getattr(self,'prior',None)
            if not self.trial and not self.parts and last and last['key'][:2]==(self.model,self.track):
                self.session.ref=last.get('gates')
        if self.session.feed(normalized) and self.trial:
            self.dirty |= bool(f.crash or f.pit)
            self.lap_surfaces.update({f.front_contact,f.rear_contact}-{0})
    def receive(self,packet,metadata=None):
        if (self.stopped or self.conflicting_bike) and packet[:4] in (b'FIN1',b'LAP1'):return
        if len(packet)==8 and packet[:4]==b'FIN1':
            s=self.session
            if s.first and s.first.run==struct.unpack_from('<I',packet,4)[0] and s.prev and s.prev.speed>4 and not s.prev.crash and not s.prev.pit:
                s.timing.mark(s.prev.time,(s.prev.x,s.prev.z),s.prev,s.timing.dist)
            return
        if len(packet)==24 and packet[:4]==b'LAP1':
            run,num,invalid,ms,best=struct.unpack_from('<Iiiii',packet,4)
            if self.session.first and run==self.session.first.run:self.session.timing.finish(self.session.prev,num,ms,invalid)
            if self.trial and self.session.first and run==self.session.first.run and num not in self.laps:
                self.laps[num]=ms if not self.dirty and not invalid and 10000<ms<3600000 else None
                self.lap_info[num]=(self.session.prev.time,self.lap_surfaces)
                self.lap_surfaces=set()
                self.dirty=False
            return
        f=decode(packet,metadata)
        if f:self.add(f)
        return f
    def compare(self,r):
        times=[x/1000 for x in self.laps.values() if x]
        if not self.track or len(times)<3:return 'Need a track ID and three complete clean laps.'
        med=statistics.median(times)
        key=(self.model,self.track,frozenset((digest(self.base),digest(self.trial))),tuple(r['roads']),r.get('rubber'))
        valid=[]
        seen=set()
        for p in r['passes']:
            if p['start'] in seen:continue
            for n,(t,_) in self.lap_info.items():
                ms=self.laps[n]
                if ms and t-ms/1000<=p['start'] and p['start']+p['window']<=t+.01:
                    valid.append(dict(p,clean_lap=n))
                    seen.add(p['start'])
                    break
        if not valid:return 'No aligned sections within clean laps. Repeat the run.'
        summary=dict(key=key,base=digest(self.base),name=self.path.name,med=med,spread=mad(times),passes=valid,gates=r['gates'])
        prev=self.comparison
        if prev.get('key')!=key or prev.get('base')==summary['base']:
            prev.clear();prev.update(summary)
            return f'A  ·  {med:.3f} s median  /  MAD {mad(times):.3f} s. Load {Path(self.altpath).name} and repeat.'
        import coach
        from performance import pace_signal,trial_signal
        def sections(rows):
            buckets={}
            rear=(r.get('rubber') or ((None,None),(None,None)))[1][1]
            for p in rows:
                # Keep warm and cold passes apart even inside the 14°C tolerance.
                temp=p['temp']
                zone=None if not rear else ('unknown' if not 0<temp<250 else
                    'cold' if temp<rear-5 else 'hot' if temp>rear+5 else 'in range')
                group=(p['id'],p['end'],p['until'],p.get('brake'),zone)
                buckets.setdefault(group,[]).append(p)
            return buckets
        before=sections(prev['passes'])
        after=sections(valid)
        # coach.match consumes each pass at most once, without consulting hits.
        pairs=[pair for group,rows in before.items() if group in after
               for pair in coach.match(rows,after[group])]
        delta,spread,pace=pace_signal(prev['med'],med,prev['spread'],mad(times))
        r['ab_status']='Early comparison'
        r['comparison']=f"A {prev['med']:.3f} s   B {med:.3f} s   gain {delta:+.3f} s   noise ±{spread:.3f} s   {len(pairs)} matched sections"
        def laps(rows):
            return min(len({p.get('clean_lap') for p in side}) for side in zip(*rows)) if rows else 0
        if laps(pairs)<3:return 'Inconclusive. Match sections across three clean laps per setup.'
        r['ab_status']=pace
        targets=[(a,b) for a,b in pairs if a['hits']]
        if laps(targets)<2:return 'Inconclusive. Need affected sections on two different laps.'
        gain=statistics.median(a['window']-b['window'] for a,b in targets)
        old=sum(bool(a['hits']) for a,b in pairs)
        new=sum(bool(b['hits']) for a,b in pairs)
        r['comparison']+=f'\nAffected sections  {gain:+.3f} s median gain   flagged passes {old} → {new} of {len(pairs)}'
        signal=trial_signal(pace,old,new)
        if signal=='keep' and gain>.02:msg='Keep B. Lap time and affected sections improved.'
        elif signal=='review':msg='Revert to '+prev['name']+'. Pace and flagged passes worsened.'
        elif pace=='Within variation':return 'Within variation. Repeat B or return to A to check for rider drift.'
        else:return 'Inconclusive. Pace and symptoms need a consistent result. Repeat B.'
        r['winner']='B' if msg.startswith('Keep') else 'A'
        prev.clear()
        return msg
    def finish(self,discard=False):
        if self.closed:raise ValueError('Already evaluated.')
        self.closed=True
        if self.auto and not self.base and not self.conflicting_bike:
            self.conflict=(self.lookup_status+'   ·   '+self.live_name if self.live_name else 'No setup name received. Check info = 1 in proxy_udp.ini.')
        import benchmark
        benchmark.close(self)
        r=self.session.report()
        r['limits']=self.session.limits
        if self.trial:
            from performance import audit
            valid=[x for x in audit(self.session) if not x['reason']]
            self.laps={n:round(x['time']*1000) for n,x in enumerate(valid)}
            self.lap_info={n:(x['end'],None) for n,x in enumerate(valid)}
        r['proposal']=None
        if discard:return r
        import insights
        insights.attach(self,r)
        import coach
        coach.summarize(self,r)
        import adviser
        adviser.collect(self,r)
        if not self.rows:r['reason']='Waiting for valid frames. Check the live feed.'
        elif self.conflicting_bike:r['reason']=self.rejected
        elif not self.session.roads and (not self.session.distance or max(self.session.distance.values())<.8*sum(self.session.distance.values())):
            r['reason']='Mixed surfaces. Set the pavement IDs in Options and repeat.'
        elif self.conflict:
            r['reason']=self.conflict
            r['eligible']=self.confirmed and not self.trial
            r['matchable']=bool(self.confirmed and not self.trial)
            if not self.trial:
                adviser.rank(self,r,None)
        elif not still_available(self.path,self.base):
            r['reason']='Baseline unavailable or changed. Suggestions only.'
            adviser.rank(self,r,self.base)
            r['trials']=[(f,t,None) for f,t,d in r['trials']]
        elif self.trial:
            r['eligible']=True;r['reason']=self.compare(r)
            adviser.rank(self,r,self.base)
            r['trials']=[(f,t,None) for f,t,d in r['trials']]
        else:
            r["eligible"]=True
            self.propose(r)
        return r
    def propose(self,r,refresh=False):
            from garage import trials
            context=(self.model,self.track.casefold(),tuple(r['roads']),tuple(r.get('limits',())),self.reverse,r.get('rubber'))
            if not refresh:self.net.memory.blocked.clear()
            if not refresh and self.track and self.confirmed and self.reported_setup:
                r['feedback']=self.net.memory.assess(context,self.base,r['episodes'])
                r['outcomes']=self.net.memory.results
                r['chart']=self.net.memory.chart
                r['trialbase']=self.net.memory.source_digest
            import adviser
            decisions,candidates=adviser.rank(self,r,self.base)
            r['proposal']=None
            writable={f['issue']:data for f,step,data in decisions if data is not None}
            if writable:
                data,chosen=plan(self.base,writable,list(writable),self.cap)
                r['proposal']=Proposal(self.path,self.base,data,chosen,self.tag)
                if self.track and self.confirmed and self.reported_setup and not self.net.memory.blocked:
                    names=', '.join('Front springs' if f.get('pair') else trials[f['issue']][0] for f,t,d in decisions if f['issue'] in chosen)
                    r['proposal'].learning=(self.net.memory,context,r['episodes'],names)
            if decisions:r['reason']='Recommended garage changes'
            elif not any(level>=2 for level in self.scope.values()):r['reason']='Suggestions are off. See Garage for enabled analysis.'
            elif self.net.memory.blocked:r['reason']='Hold the previous adjustment. Review the trial result.'
            elif candidates:r['reason']='Hold setup. The proposed direction is at a limit or the live setting differs.'
            elif r['events']:r['reason']='Hold setup. No isolated setup cause identified. Review the incidents below.'
            elif r['cost']==0:r['reason']='Hold setup. No repeatable incident loss detected.'
            else:r['reason']='Hold setup. No qualifying incidents on the selected surface.'

def versioned(path):
    """A bare name is the 1.0 baseline. Increment the minor number as an integer."""
    import re
    path=Path(path)
    match=re.fullmatch(r'(.+?)\s+[vV]([0-9]+)\.([0-9]+)',path.stem)
    stem,major,minor=(match[1].rstrip(),int(match[2]),int(match[3])) if match else (path.stem,1,0)
    pattern=re.compile(re.escape(stem)+r'\s+v'+str(major)+r'\.([0-9]+)\.stp',re.I)
    for sibling in path.parent.iterdir():
        found=pattern.fullmatch(sibling.name)
        if found:minor=max(minor,int(found[1]))
    for step in range(1,10001):
        yield path.with_name(f'{stem} v{major}.{minor+step}.stp')

class Proposal:
    def __init__(self,path,base,data,ids,tag):
        self.path,self.base,self.data,self.ids,self.tag=path,base,data,ids,tag
        self.written=False;self.learning=None
    def save(self):
        if self.written:raise ValueError('This run already produced a setup.')
        if read_setup(self.path)!=self.base:raise ValueError('Baseline changed. Evaluate again.')
        if any(abs(a-b)>3 for a,b in differences(self.base,self.data).values()):raise ValueError('Three steps maximum.')
        if not 1<=logical_count(self.base,self.data)==len(self.ids)<=3:raise ValueError('Invalid change count.')
        for out in versioned(self.path):
            try:fp=out.open('xb')
            except FileExistsError:continue
            with fp:fp.write(self.data)
            self.written=True
            if self.learning:
                memory,context,rows,names=self.learning
                memory.remember(context,self.base,self.data,self.ids,rows,names)
                self.learning=None
            return out
        raise FileExistsError('No available filename.')
