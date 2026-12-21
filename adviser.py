"""Garage hypotheses are independent of the file writer."""
from statistics import median
from collections import Counter
from garage import schema,raw,value,supported,trials,bike_model,recommend,evidence
from math import ceil

EXTRA=['Rear sprocket','Front sprocket','Swingarm pivot','Front compound','Rear compound',
       'Front leverage','Front master cylinder','Front disc','Rear master cylinder','Rear disc','Engine mapping',
       'Primary ratio','Slipper clutch']+[f'Gear {i} ratio' for i in range(1,7)]
CONTROLS=['Front springs']+[x for x in schema if x not in ('Left spring','Right spring')]+EXTRA
WRITABLE=({'Front springs'}|{x[0] for x in trials.values()})-{'Rear sprocket'}
def defaults():
    return {key:3 if key in WRITABLE else 2 for key in CONTROLS}
def settings(values):
    if values is None:return defaults()
    if not isinstance(values,dict):raise ValueError('Invalid channel selection.')
    return {key:min(limit,values[key]) if type(values.get(key)) is int and values[key]>=0 else 0 for key,limit in defaults().items()}

def channel(f):
    return f.get('channel') or ('Front springs' if f.get('pair') else trials[f['issue']][0])

class Samples:
    def __init__(self):
        self.launch=None;self.starts=[];self.last=None
        self.limiter=Counter();self.shifts=Counter()
        self.ribs=[Counter(),Counter()]
        self.prior=0;self.rpm=0
    def feed(self,f,dt,limit):
        if self.last is None or abs(self.last-f.time)>.01:
            self.launch=None;self.prior=0
        self.last=f.time+dt
        if f.speed<2 and f.gear==1 and f.request>.35 and f.clutch>.3:
            if not self.launch or self.launch['moving']:
                self.launch=dict(moving=False,spin=0.,lift=0.,at=0.,rpm=0,second=0.)
            self.launch['rpm']=max(self.launch['rpm'],f.rpm)
            self.launch['at']=f.time
        a=self.launch
        if a:
            elapsed=f.time-a['at']
            if f.speed>3:a['moving']=True
            if elapsed>6 or f.gear>=3 or f.speed>45:
                if a['moving'] and f.speed>=15:
                    self.starts.append(a);self.starts=self.starts[-30:]
                self.launch=None
            elif a['moving'] and f.speed>6 and f.request>.45 and f.rear_contact:
                slip=f.rear_speed>1.18*f.speed
                if f.gear==1:
                    if slip:a['spin']+=dt
                    if not f.front_contact:a['lift']+=dt
                if f.gear==2 and (slip or not f.front_contact):a['second']+=dt
        if f.speed<15 or f.gear<1 or not min(f.front_contact,f.rear_contact)>0:return
        if f.request>.94 and f.throttle>.85 and f.clutch<.08 and abs(f.lean)<12 and abs(f.rear_speed/f.speed-1)<.06 and limit>0:
            if f.rpm>=.985*limit:self.limiter[f.gear]+=dt
            if f.gear==self.prior+1 and self.prior>0 and self.rpm>.85*limit and f.rpm<.58*limit:self.shifts[f.gear]+=1
        self.prior=f.gear;self.rpm=f.rpm
        if abs(f.lean)<10 and f.front_brake<.15:
            for hist,(l,m,r) in zip(self.ribs,[(f.front_left,f.front_mid,f.front_right),(f.rear_left,f.rear_mid,f.rear_right)]):
                if all(0<v<200 for v in (l,m,r)):
                    hist[round(m-(l+r)/2)]+=dt

def collect(rec,r):
    from performance import audit
    from insights import percentile
    s=rec.session;obs=s.selected.samples
    laps=audit(s)
    fuel=[]
    prev=s.timing.start
    for v,mark in zip(laps,s.timing.marks):
        used=v['fuel']-mark['fuel']
        if not v['reason'] and .01<used<10 and abs(v['end']-v['time']-prev['time'])<1:fuel.append(used)
        prev=mark
    r['observations']=dict(launch=obs.starts,limit=dict(obs.limiter),drop=dict(obs.shifts),
        ribs=[(sum(h.values()),percentile(h)) for h in obs.ribs],burn=fuel,planned=getattr(rec,'planned',0))

def hypotheses(rec,r,base):
    b=r.get('balance',{});obs=r.get('observations',{})
    events=r.get('events',[]);candidates={}
    known=base is not None and bike_model(rec.model)==supported.casefold()
    def add(name,step,metric,why,group,priority=1,ids=(),action=None):
        if name in candidates or not rec.scope.get(name,0):return
        text=f"{name}   {step:+d} step"+('s' if abs(step)>1 else '')
        if action:text=name+'   ·   '+action
        elif known and name in schema:
            off,hi,zero,slope,unit=schema[name]
            start=raw(base,name)
            if start>hi:return
            end=max(0,min(hi,start+step*(1 if slope>0 else -1)))
            if end==start:return
            delta=(end-start)*(1 if slope>0 else -1)
            text=f"{name}   {delta:+d} step"+('s' if abs(delta)>1 else '')+f"   ·   {value(name,start)} → {value(name,end)}"
        focus=[j for j,e in enumerate(events) if e['index'] in ids]
        f=dict(issue=100+CONTROLS.index(name),channel=name,manual=True,metric=metric,
               reference=why,phase=group,confidence='Low',event_ids=set(),priority=priority,
               group=group,writable=False,score=priority,auto=False)
        if focus:
            f['focus']=max(focus,key=lambda j:events[j].get('repeat',1))
            f['returns']=events[f['focus']].get('repeat',1)
            if set(ids)&{0,1,16}:
                target=r.get('balance',{}).get('targets',[None,None])[1]
                temps=[events[j].get('tread',(0,0))[1] for j in focus if events[j]['index'] in (0,1,16)]
                if target and temps and sum(0<t<target-5 for t in temps)*2>=len(temps):
                    f['priority']=0;f['cold']='Repeat at working temperature before changing hardware.'
                    f['reference']=f['cold']+' '+why
        candidates[name]=(f,text,None)
    def count(*ids):
        last=-1e6;n=0
        for e in events:
            if e['index'] in ids and e['start']-last>=1:
                n+=1;last=e['start']
        return n
    rear=count(30,5);lift=count(2);wobble=count(28)
    spin=count(0,16);entry=count(1);front=count(3);back=count(13)
    if rear>=3:
        add('Rear spring',1,f'{rear} sustained squat or near-limit events','Recheck rider sag and exit grip after a stiffer spring.','Rear support',4,(30,5))
    elif count(23)>=3 and not rear:
        add('Rear spring',-1,f'{count(23)} impacts with rear travel left','Check damping first. Retest with a softer spring only if sag permits.','Rear support',1,(23,))
    if wobble>=2:
        metric=f'{wobble} steering oscillations'
        for name,d in [('Rake angle',1),('Fork offset',-1),('Steer offset',-1),('Rear ride height',-1),('Fork height',-1)]:
            add(name,d,metric,'Test one geometry change at a time. Confirm trail increases in the garage and recheck turn-in.','Stability',2,(28,))
    if lift>=2:
        metric=f'{lift} front lifts under drive'
        add('Swingarm length index',1,metric,'Verify a longer wheelbase in the garage. Compare front lift at the same throttle.','Drive geometry',3,(2,))
        add('Rear ride height',1,metric,'Check forward load in the garage and recheck entry stability.','Drive geometry',1,(2,))
    if rear>=3 and spin>=2:
        add('Swingarm pivot',1,f'{rear} rear support events and {spin} slip events','Use only if the bike offers more anti-squat. Check bump grip on exit.','Rear support',2,(30,5), 'Try one step toward more anti-squat')
    if rear>=3 and b.get('sag_delta',[None,None])[1] is not None and b['sag_delta'][1]>=2:
        add('Rod length',1,f"Rear sag +{b['sag_delta'][1]:.1f} mm and {rear} support events",'Correct sag first. Linkage direction varies. Verify ride height in the garage.','Rear support',1,(30,5),'If still low, try one step toward higher rear ride height')
    if entry>=2:
        add('Slipper clutch',1,f'{entry} rear deficits under engine braking','Check entry stability away from shifts and rear brake use.','Entry',1,(1,),'One step more slip on overrun')
    for n,wheel,counted,ids in [('Front','front',front,(3,)),('Rear','rear',back,(13,))]:
        if counted>=3:
            metric=f'{counted} separate {wheel} braking slip events'
            why='Try less brake gain. Recheck stopping distance with the same input.'
            add(n+' master cylinder',1,metric,why,n+' brake',2,ids,'Next larger bore')
            add(n+' disc',-1,metric,why,n+' brake',1,ids,'Next smaller diameter, same material')
            if wheel=='front':add('Front leverage',-1,metric,why,n+' brake',2,ids,'One step less mechanical advantage')
    if spin>=3 and not any(t[1]=='Below' for t in b.get('tires',[]) if t[0]=='Rear'):
        add('Engine mapping',-1,f'{spin} repeated slip events on drive','Compare exit acceleration at similar lean.','Drive',2,(0,16),'Try the next softer torque map')
    for i,(name,state,detail,share) in enumerate(b.get('tires',[])):
        target=b.get('targets',[None,None])[i]
        if not target or r.get('moving_s',0)<60:continue
        duration,diff=obs.get('ribs',[(0,None)]*2)[i]
        if duration>=15 and diff is not None and abs(diff)>=8:
            add(name+' pressure',-1 if diff>0 else 1,f'Center vs shoulders {diff:+g} °C over {duration:.0f} s upright','Check hot pressure first. Tread heat also depends on layout and lean. Compare spread at the same pace.',name+' tire',2)
        if state in ('Below','Above') and duration>=10:
            add(name+' compound',1,detail,'Verify tire choice for the conditions and compare time in range.',name+' tire',1,(), 'Try a '+('lower' if state=='Below' else 'higher')+' temperature compound')
    if len(obs.get('burn',[]))>=2 and obs.get('planned'):
        burn=median(obs['burn']);need=ceil(burn*(obs['planned']+1))
        metric=f"{burn:.2f} L/lap over {len(obs['burn'])} laps   ·   {obs['planned']} planned + 1 reserve"
        if known:
            start=raw(base,'Fuel')+1;delta=max(-3,min(3,need-start))
            if need>22:add('Fuel',1,metric,'Shorten the stint or plan a pit stop.','Fuel',3,(),f'{need} L exceeds the 22 L profile limit')
            if delta:add('Fuel',delta,metric,f'Plan for {need} L. Check capacity and race distance. A single trial may not cover the full difference.','Fuel',3)
        else:add('Fuel',1,metric,'Check tank capacity before the run.','Fuel',3,(),f'Plan for {need} L including reserve')
    launches=obs.get('launch',[])
    for name,k in [('Launch RPM','spin'),('Launch disable gear','second')]:
        bad=sum((max(a['spin'],a['lift']) if k=='spin' else a[k])>=.2 for a in launches)
        if bad>=2:
            add(name,-1 if k=='spin' else 1,f"{bad}/{len(launches)} starts with slip or lift in "+('first' if k=='spin' else 'second'),'Use only with launch control enabled. Compare repeated standing starts.','Launch',3)
    for gear in range(1,7):
        t=obs.get('limit',{}).get(gear,0);drop=obs.get('drop',{}).get(gear,0)
        if t>=1 or drop>=3:
            add(f'Gear {gear} ratio',1,f'{t:.1f} s near limiter' if t>=1 else f'{drop} shifts below 58% of limiter','Check shift points and adjacent gear spacing first.','Gearing',2,(), 'One ratio '+('taller' if t>=1 else 'shorter'))
    if count(25)>=2 or count(26)>=2 or lift>=2 or spin>=3:
        tall=count(25)>=2 or lift>=2 or spin>=3
        metric=f"{count(25)} limiter events   ·   {count(26)} weak top gear pulls   ·   {spin+lift} drive events"
        add('Front sprocket',1,metric,'Alternative to changing the rear sprocket. Check final ratio.','Gearing',1,(),'+1 tooth' if tall else '−1 tooth')
        add('Primary ratio',1,metric,'Use only when the same issue occurs across gears.','Gearing',1,(),'One ratio '+('taller' if tall else 'shorter'))
    return list(candidates.values())

def rank(rec,r,base):
    scope=rec.scope
    r['scope']=scope.copy()
    signals=evidence(r,scope)
    observed={channel(f):f['metric'] for f in signals if scope.get(channel(f))==1}
    signals=[f for f in signals if scope.get(channel(f),0)>=2]
    # File eligibility never enters the ranking. Keep alternatives for the garage.
    catalog={}
    core=recommend(base,rec.model,rec.reverse,rec.net,signals,6,catalog)
    hints=hypotheses(rec,r,base)
    observed.update({channel(f):f['metric'] for f,t,d in hints if scope.get(channel(f))==1})
    r['observed']=observed
    extras=sorted([a for a in hints if scope.get(channel(a[0]),0)>=2],key=lambda row:-row[0]['priority'])
    full=[a for a in core+extras if not a[0].get('cold')]+[a for a in core+extras if a[0].get('cold')]
    r['guide']={channel(f):(text,f['metric'],f.get('cold') or ('Check sag first.' if f.get('sag_warning') else f.get('reference',''))) for f,text,_ in list(catalog.values())+extras}
    selected=[];seen=set()
    groups={'Rear sprocket':'Gearing','Steering damper':'Stability','Rear preload':'Rear support','Rear low-speed compression':'Rear support'}
    for item in full:
        f=item[0];name=channel(f)
        group=f.get('group') or groups.get(name,name)
        if group in seen or name in seen:continue
        if group=='Gearing' and 'Drive geometry' in seen:continue
        if group=='Drive geometry' and 'Gearing' in seen:continue
        seen.update((group,name));selected.append(item)
    primary=[]
    for f,text,data in selected[:rec.cap]:
        if scope.get(channel(f),0)<3:
            if data is not None:f['excluded_export']=True
            data=None;f['writable']=False
        primary.append((f,text,data))
    r['trials']=primary
    r['extras']=(selected[rec.cap:]+[a for a in extras if a not in selected])[:3]
    return primary,signals

def view(r):
    guide=r.get('guide',{})
    lines=['#Garage review','~Alternative trials address overlapping symptoms. Test one alternative at a time.']
    for n,(title,metric,reason) in guide.items():
        lines+=['*'+title,metric]
        if reason:lines.append('~'+reason)
    scope=r.get('scope',defaults())
    diagnostics=[k for k,v in scope.items() if v==1]
    if diagnostics:
        lines.append('#Analysis only')
        for k in diagnostics:lines.append(k+'    ·    '+r.get('observed',{}).get(k,'No qualifying evidence'))
    lines+=['#Hold   /   no supported change']
    for keys in (CONTROLS[:24],CONTROLS[24:]):
        rest=[k for k in keys if k not in guide and scope.get(k,0)>=2]
        if rest:lines+=['~'+'   ·   '.join(rest)]
    off=sum(v==0 for v in scope.values())
    if off:lines.append(f'~{off} settings excluded from analysis.')
    return lines+['~Only use controls available on your bike. TC and anti-wheelie are excluded.']
