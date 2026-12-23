"""Short-lived riding phase summaries, robust references and trial feedback."""
from collections import deque
from statistics import median
from math import hypot
from hashlib import sha256

def compatible(a,b,same_place=False):
    if a['mode']!=b['mode'] or abs(a['gear']-b['gear'])>1:return False
    if abs(a['speed']-b['speed'])>max(6,a['speed']*.2):return False
    if abs(a['lean']-b['lean'])>12 or abs(a['load']-b['load'])>.18:return False
    if a['weather']!=b['weather'] or abs(a['fuel']-b['fuel'])>4:return False
    if abs(a['tyre']-b['tyre'])>14:return False
    if (a['temp'] is None)!=(b['temp'] is None):return False
    if a['temp'] is not None and abs(a['temp']-b['temp'])>6:return False
    if same_place and (hypot(a['x']-b['x'],a['z']-b['z'])>35 or a['ux']*b['ux']+a['uz']*b['uz']<.8):return False
    return True

class Segments:
    def __init__(self):
        self.rows=deque(maxlen=600)
        self.current=None
    def split(self):
        self.current=None
    def feed(self,f,dt,a,b,slip,ref,rear_ref=None):
        mode='brake' if f.front_brake>.1 else 'drive' if f.request>.4 else 'corner' if abs(f.lean)>15 else 'coast'
        load=f.front_brake if mode=='brake' else f.request
        row=self.current
        if not row or row['mode']!=mode:
            speed=max(1,hypot(f.vx,f.vz))
            row=dict(start=f.time,mode=mode,speed=f.speed,gear=f.gear,lean=abs(f.lean),load=load,
                weather=f.weather,temp=f.track_temp,tyre=f.front_mid if mode=='brake' else f.rear_mid,fuel=f.fuel,x=f.x,z=f.z,
                ux=f.vx/speed,uz=f.vz/speed,seconds=0,peak={},hits={})
            self.rows.append(row);self.current=row
        row['seconds']+=dt
        if mode=='brake' and row['seconds']<=.32:
            row['rise']=max(row.get('rise',0),f.front_brake)
        row['load']=max(load,row['load'])
        peaks=row['peak']
        if f.front_contact and f.rear_contact:
            for i,v in ((0,100*slip),(1,-100*slip),(11,-a),(17,ref-f.fork_mm if ref else 0),
                        (30,rear_ref-f.shock_mm if rear_ref else 0),(22,-a),(23,-b),(28,abs(f.steer)),(29,-b)):
                if i==11 and row['seconds']>.38:continue
                peaks[i]=max(peaks.get(i,0.),v)
        return row

# Probe physics threshold and measured episode severity. Ratios have no units.
def ratio(e):
    i=e['index']
    if i in (4,5):return 1+e['peak']/(10 if i==4 else 5)
    if i==2:return e['duration']/.30
    floor=e.get('trigger') or {0:11.5,1:10,6:6,7:3,8:7.8,9:3.9,11:130,16:11.5,17:55,22:95,23:65,24:30,28:.7,29:80,30:20}.get(i)
    return e['peak']/floor if floor else 1.

def refine(f,events,rows):
    i=f['issue']
    thresholds={0:11.5,1:10,2:.3,6:6,7:3,8:7.8,9:3.9,11:130,16:11.5,17:55,22:95,23:65,24:30,28:.7,29:80,30:20}
    if i in (17,30) and events:thresholds[i]=median(e.get('trigger',thresholds[i]) for e in events)
    if i in thresholds:
        v=median(e['duration'] if i==2 else e['peak'] for e in events)
        f['chart']=['trigger',v,thresholds[i],None,'']
    elif i in (4,5) and events[0]['limit']:
        v=events[0]['limit']-median(e['peak'] for e in events)
        if v>=0:f['chart']=['trigger',v,events[0]['limit'],None,' mm']
    by_start={r['start']:r for r in rows if r['seconds']>=.14}
    targets=[by_start[t] for t in set(e.get('episode') for e in events) if t in by_start]
    if not targets:
        f.update(confidence='Low',size=1,reference='No comparable riding phases yet.')
        if f.get('incident'):f['auto']=False
        return
    anchor=max(targets,key=lambda a:sum(compatible(a,b) for b in targets))
    peers=[b for b in by_start.values() if compatible(anchor,b)]
    hit=[b for b in targets if b in peers]
    n=len(hit)
    f['similar']=n
    f['reference']=f"{n}/{len(peers)} similar {anchor['mode']} phases affected"
    clean=[b['peak'][i] for b in peers if i not in b['hits'] and i in b['peak']]
    values=[b['peak'][i] for b in hit if i in b['peak']]
    unusual=False
    if len(clean)>=3 and values:
        center=median(clean)
        mad=median(abs(x-center) for x in clean)
        unit={0:'%',1:'%',17:' mm',30:' mm',28:'°'}.get(i,' mm/s')
        f['reference']+=f"   ·   Peak medians {median(values):.1f} vs {center:.1f}{unit} clean (MAD {mad:.1f})"
        if 'chart' in f:f['chart'][3:]=[center,unit]
        unusual=median(values)>center+max(3*mad,.2*abs(center),.01)
    if i in (4,11,17,24):
        # Compare the rider's early brake demand only to unaffected approaches
        # in a similar speed, gear and peak-load band.
        ok=[b['rise'] for b in peers if i not in b['hits'] and 'rise' in b]
        affected=[b['rise'] for b in hit if 'rise' in b]
        if len(ok)>=4 and len(affected)>=2:
            center=median(ok);spread=median(abs(v-center) for v in ok)
            if abs(median(affected)-center)>max(.12,3*spread):
                f['input_note']=f"Early brake demand {median(affected):.0%} vs {center:.0%} on {len(ok)} unaffected approaches. Match brake application first."
    if not f.get('incident'):
        f['confidence']='High' if min(f['affected'],f['total']-f['affected'])>=3 and not f['confounded'] else 'Moderate'
        return
    severity=median(ratio(e) for e in events if e.get('episode') in {b['start'] for b in hit})
    f['severity']=severity
    # Penalize small samples and normalize by opportunities. One affected
    # phase is one vote regardless of event count or telemetry rate.
    from math import sqrt
    total=len(peers)
    p=n/total
    z=1.645
    lower=(p+z*z/(2*total)-z*sqrt(p*(1-p)/total+z*z/(4*total**2)))/(1+z*z/total)
    f['opportunities']=total
    f['score']=lower*min(2,severity)*(1.25 if unusual else 1)
    f['confidence']='Moderate' if n>=2 else 'Low'
    f['auto']=f['auto'] and n>=2
    f['size']=1
    if n>=3 and severity>=1.4 and (unusual or n/len(peers)>=.6):f['size']=2
    if n>=5 and severity>=1.8 and unusual:f['size']=3
    if i in (0,2,16,25,26):f['size']=1
    if n<2:f['reference']+='   ·   preliminary'

def key(data):return sha256(data).digest()

class Memory:
    """Retain only the last exported trial's target phase summaries and bounded feedback."""
    def __init__(self):
        self.pending={}
        self.context=None
        self.votes={}
        self.blocked=set()
    def remember(self,context,base,result,ids,rows,names):
        # Retain all comparable returns, including clean approaches. Only keeping
        # the bad ones conditions the baseline on the outcome being measured.
        anchors=[r for r in rows if r['seconds']>=.14 and any(i in r['hits'] for i in ids)]
        target=[]
        for row in rows:
            if row['seconds']<.14:continue
            relevant=tuple(i for i in ids if any(i in a['hits'] and compatible(a,row,True)
                and .55<=row['seconds']/a['seconds']<=1.8 for a in anchors))
            if relevant:
                target.append(dict(row,peak={},hits={i:row['hits'][i] for i in relevant if i in row['hits']},targets=relevant))
        if target:
            fingerprint=key(result)
            target=target[-120:]
            target[0]['source_digest']=key(base).hex()
            self.pending[fingerprint]=(context,tuple(ids),target,names)
            if len(self.pending)>3:self.pending.pop(next(iter(self.pending)))
    def assess(self,context,data,rows):
        self.blocked=set();self.chart=None;self.source_digest=None;self.results=[]
        if context!=self.context:
            self.votes.clear();self.context=context
            self.pending.clear()
        fingerprint=key(data)
        if fingerprint not in self.pending:return []
        ctx,ids,previous,names=self.pending[fingerprint]
        # One-to-one assignment in order of match quality. Never select on symptoms.
        edges=[]
        for i,a in enumerate(previous):
            for j,b in enumerate(rows):
                if b['seconds']<.14 or not compatible(a,b,True) or not .55<=b['seconds']/a['seconds']<=1.8:continue
                distance=hypot(a['x']-b['x'],a['z']-b['z'])
                cost=distance/35+abs(a['speed']-b['speed'])/6+abs(a['load']-b['load'])/.18+abs(a['seconds']-b['seconds'])/a['seconds']
                edges.append((cost,i,j))
        used=set();chosen=set();pairs=[]
        for _,i,j in sorted(edges):
            if i in chosen or j in used:continue
            used.add(j);chosen.add(i);pairs.append((previous[i],rows[j]))
        # A combined test needs evidence for every selected target.
        def enough(i):
            subset=[a for a,b in pairs if i in a.get('targets',a['hits'])]
            return len(subset)>=3 and sum(i in a['hits'] for a in subset)>=2
        if any(sum(i in a.get("targets",a["hits"]) for a in previous)<3 for i in ids):
            self.blocked.update(ids)
            return ["Baseline too short   ·   "+names,"Repeat the original setup for three comparable passes before exporting another trial."]
        if not all(enough(i) for i in ids) or len(pairs)<3 or len(pairs)<.5*len(previous) or sum(bool(a['hits']) for a,b in pairs)<2:
            self.blocked.update(ids)
            return ['Trial pending   ·   '+names,f'{len(pairs)}/{len(previous)} comparable passes. Repeat the same sections at similar speed and load.']
        def burden(row,targets):
            return min(1.,sum(row['hits'].get(i,0) for i in targets)/row['seconds'])
        old=sum(burden(a,a.get('targets',a['hits'])) for a,b in pairs)/len(pairs)
        new=sum(burden(b,a.get('targets',a['hits'])) for a,b in pairs)/len(pairs)
        if old<=0:return []
        import coach
        self.results=coach.evaluate(ids,names,pairs)
        self.chart=['compare',old,new]
        self.source_digest=previous[0].get('source_digest')
        change=round((new-old)/old,10)
        state='Reduced' if change<=-.2 else 'Worsened' if change>=.2 else 'Little change'
        del self.pending[fingerprint]
        if len(ids)==1 and all('targets' in a for a,b in pairs):
            i=ids[0]
            self.votes[i]=max(-2,min(2,self.votes.get(i,0)+(1 if change<=-.2 else -1 if change>=.2 else 0)))
        if change>=.2:self.blocked.update(ids)
        return [f"{state}   ·   {names}",f"Mean time share with symptom {100*old:.1f}% → {100*new:.1f}% over {len(pairs)} matched passes"+('   ·   combined trial' if len(ids)>1 else '')]
