"""Run summaries from accepted road samples. No packet or lap trace."""
from collections import Counter,defaultdict
from statistics import median

def pct(h,q=.5):
    at=sum(h.values())*q
    for k,v in sorted(h.items()):
        at-=v
        if at<=0:return k

class Profile:
    def __init__(self):
        self.style=defaultdict(Counter)
        self.bands={}
        self.zones=[[Counter() for _ in range(3)] for _ in range(2)]
        self.heat=[[0.,0.,0.,None,0.,0.] for _ in range(2)]
        from benchmark import CHART
        self.ranges=[{t:[0.,0.,0.,None,0.,0.] for t in (*table.values(),None)} for table in CHART]
        self.end=None
    def take(self,f,dt,old,step,a,b,slip,known,targets):
        if f.speed<15 or not f.front_contact or not f.rear_contact:return
        gap=self.end is None or abs(f.time-self.end)>.001
        self.end=f.time+dt
        for i,vs in enumerate(((f.front_left,f.front_mid,f.front_right),(f.rear_left,f.rear_mid,f.rear_right))):
            # Six constant-sized accumulators per wheel allow late setup
            # discovery without storing a temperature trace.
            bank=self.ranges[i]
            if targets[i] not in bank:bank[targets[i]]=[0.,0.,0.,None,0.,0.]
            self.heat[i]=bank[targets[i]]
            if not all(0<v<250 for v in vs):
                for h in bank.values():h[1]=0
                continue
            for hist,x in zip(self.zones[i],vs):hist[round(x)]+=dt
            temp=round(median(vs))
            for target,h in bank.items():
                h[0]+=dt
                if not target:continue
                if gap:h[1]=0
                if abs(temp-target)<=5:
                    h[1]+=dt;h[2]=max(h[2],h[1])
                    if h[3] is None and h[1]>=2-1e-7:h[3]=h[0]-h[1]
                    if h[3] is not None:h[4]+=dt
                else:h[1]=0
                if h[3] is not None:h[5]+=dt
        def add(name,x):self.style[name][round(x)]+=dt
        if abs(f.lean)>15:add('Corner lean',abs(f.lean))
        braking=f.front_brake>.1
        drive=f.request>.4 and max(f.front_brake,f.rear_brake)<.06
        if braking:add('Front brake',100*f.front_brake)
        if drive and known:add('Drive slip',100*slip)
        if old and not gap and step>=.001 and f.request-old.request>.005 and f.gear==old.gear:
            add('Throttle opening',min(2000,100*(f.request-old.request)/step))
        if not (0<f.fork_mm<1500 and 0<f.shock_mm<1500):return
        if braking or drive:
            v=a if braking else b
            if -2000<v<0:add('Fork compression' if braking else 'Shock compression',-v)
        if abs(f.lean)>25 or abs(f.az)>2 or abs(f.pitchrel)>20:return
        if braking and f.az<-.2:mode='Braking'
        elif drive and f.az>.15:mode='Drive'
        else:return
        key=(mode,int(f.speed*3.6//20)*20,int(abs(f.az)*5))
        band=self.bands.setdefault(key,[Counter() for _ in range(3)])
        for h,x in zip(band,(f.pitchrel,f.fork_mm,f.shock_mm)):h[round(x,1)]+=dt

def summarize(rec,r):
    road=rec.session.selected
    p=road.profile
    style={name:(pct(h),pct(h,.9)) for name,h in p.style.items() if sum(h.values())>=.5}
    bands={k:[pct(h) for h in row] for k,row in p.bands.items() if sum(row[0].values())>=1}
    thermal=thermal_lines(r,p.ranges,p.zones)
    recovery=[]
    for i,d in enumerate(road.dampers):
        n=('Fork','Shock')[i]
        packing=sum(e['index']==6+i for e in r['events'])
        if d.recovery:
            recovery.append(f"{n}   ·   90% return {1000*median(v[1] for v in d.recovery):.0f} ms over {len(d.recovery)} cycles   ·   {packing} packing events")
        elif packing:recovery.append(f'{n}   ·   {packing} packing events')
    r['coach']=dict(style=style,bands=bands,thermal=thermal,recovery=recovery)
    sections(r)
def thermal_lines(r,ranges,zone_hist):
    thermal=[];balance=r['balance']
    for i,(n,state,detail,share) in enumerate(balance['tires']):
        total,_,longest,first,held,after=ranges[i].get(balance['targets'][i],ranges[i][None])
        if not total:continue
        zones=' / '.join(str(pct(h)) for h in zone_hist[i])
        thermal.append(f'*{n}   ·   Left / center / right   {zones} °C')
        target=balance['targets'][i]
        if not target:continue
        if first is None:thermal.append('No continuous 2 s in range.')
        else:thermal.append(f'In range after {max(0,first):.1f} s   ·   held {held/after:.0%} after confirmation   ·   longest {longest:.1f} s')
        if i:
            temps=[e['tread'][1] for e in r['events'] if e['index'] in (0,15,16,19) and 0<e['tread'][1]<250]
            if temps:
                cold=sum(x<target-5 for x in temps);warm=sum(abs(x-target)<=5 for x in temps)
                thermal.append(f'Drive slip onset   ·   {cold} cold   /   {warm} in range   /   {len(temps)-cold-warm} hot')
    return thermal

def sample(row,f,dt,old,flags):
    if not row:return
    row['minimum']=min(row.get('minimum',f.speed),f.speed)
    if f.front_contact and f.rear_contact:
        for key,v in [('fork',f.fork_mm),('shock',f.shock_mm)]:
            if 0<v<1500:row[key]=min(row.get(key,v),v)
    if flags.keys() & {0,15,16,19}:row['spin']=row.get('spin',0)+dt
    if max(f.front_brake,f.rear_brake,f.request)<.05:row['coast']=row.get('coast',0)+dt
    if old:
        if old.front_brake<=.1<f.front_brake:row.setdefault('stop',f.time-row['start'])
        if old.request<=.4<f.request and f.front_brake<.06:row.setdefault('gas',f.time-row['start'])

def groups(r,clean=None):
    out=defaultdict(list)
    for p in r.get('passes',[]):
        if clean is not None and not any(a<=p['start'] and p['start']+p['elapsed']<=b+.01 for a,b in clean):continue
        out[p['id'],p['end']].append(p)
    return out

def sections(r):
    rows=groups(r)
    events=r['events']
    by={(p['id'],p['start']):k for k,g in rows.items() for p in g}
    data={}
    for e in events:
        key=by.get((e.get('gate'),e.get('pass_start')))
        if key is None:continue
        e['section']=key
        g=rows[key]
        e['repeat']=sum(any(i==e['index'] for i,_ in p['hits']) for p in g)
    r['section_xy']={}
    for key,g in rows.items():
        a,b=[r['gates'][j] for j in key]
        r['section_xy'][key]=((a[0]+b[0])/2,(a[1]+b[1])/2)
        m=lambda name:median(p[name] for p in g)
        lines=[f"Section {key[0]+1}   ·   {len(g)} passes   ·   median {m('elapsed'):.2f} s",
            f"Entry / min / exit   {m('v')*3.6:.0f} / {m('minimum')*3.6:.0f} / {median(p['v']+p['gain'] for p in g)*3.6:.0f} km/h"]
        for field,label in [('stop','Brake'),('gas','Throttle')]:
            a=[p[field] for p in g if field in p]
            if a:
                center=median(a)
                lines.append(f'{label} +{center:.2f} s'+(f'   ·   MAD {median(abs(v-center) for v in a):.2f} s ({len(a)})' if len(a)>1 else '   ·   once'))
        if all('fork' in p and 'shock' in p for p in g):
            lines.append(f"Shortest fork / shock   {min(p['fork'] for p in g):.0f} / {min(p['shock'] for p in g):.0f} mm")
        lines.append(f"Slip   {sum(p.get('spin',0) for p in g):.2f} s total")
        data[key]=lines
    r['sections']=data

def match(g,prior):
    from dynamics import compatible
    pool=[(abs(a['v']-b['v'])+abs(a['lean']-b['lean'])/5+abs(a['request']-b['request'])*10,i,j)
          for i,a in enumerate(g) for j,b in enumerate(prior) if compatible(a,b)
          and (a['track_temp'] is None)==(b['track_temp'] is None)]
    left=set();right=set();pairs=[]
    for _,i,j in sorted(pool):
        if i in left or j in right:continue
        left.add(i);right.add(j);pairs.append((g[i],prior[j]))
    return pairs

def compare(rec,r,entry,last,base,penalty):
    c=r.get('coach')
    if c is None:return
    # Only the last accepted run supplies section references.
    clean=[(x['end']-x['time'],x['end']) for x in r['audit'] if not x['reason']]
    entry['penalty']=penalty
    entry['bands']=c['bands']
    entry['style']=c['style']
    entry['gates']=r.get('gates',[])
    fields='v lean gear request temp fuel weather track_temp elapsed gain spin coast stop gas minimum'.split()
    entry['sections']={k:[{i:p[i] for i in fields if i in p} for p in g[-12:]] for k,g in groups(r,clean).items()}
    scale=100*base['cost']
    score=scale/entry['cost']
    current=(entry['name'],score)
    c['history']=entry['history']=((last or {}).get('history',[])+[current])[-8:]
    if not last:return
    c['against']=last['name'];c['prior']=last.get('style',{})
    c['confidence']='Preliminary' if min(last['n'],entry['n'])<3 else 'Comparable runs'
    if 'penalty' in last:
        # Exact, sequential decomposition in displayed index points.
        v0=scale/last['cost']
        v1=scale/((entry['pace']+.5*last['spread'])*(1+last['penalty']))
        v2=scale/((entry['pace']+.5*entry['spread'])*(1+last['penalty']))
        c['points']=[v1-v0,v2-v1,score-v2]
    load=[]
    for mode in ('Braking','Drive'):
        keys=[k for k in c['bands'] if k[0]==mode and k in last.get('bands',{})]
        if not keys:continue
        key=max(keys,key=lambda k:(k[2],k[1]))
        dp,df,ds=[x-y for x,y in zip(c['bands'][key],last['bands'][key])]
        load.append(f'{mode}   ·   {key[1]}–{key[1]+20} km/h   ·   |a| {key[2]/5:.1f}–{(key[2]+1)/5:.1f} g')
        load.append(f'Pitch {dp:+.1f}°   ·   fork {df:+.1f} mm   ·   shock {ds:+.1f} mm')
    c['load']=load
    if not last.get('gates') or entry['gates'][:len(last['gates'])]!=last['gates']:return
    positives=[];changes=[];c['links']={}
    for k,g in entry['sections'].items():
        pairs=match(g,last.get('sections',{}).get(k,[]))
        if len(pairs)<2:continue
        deltas=[a['elapsed']-b['elapsed'] for a,b in pairs]
        d=median(deltas);mad=median(abs(x-d) for x in deltas)
        line=f'Section {k[0]+1}   ·   {d:+.3f} s   ·   {len(pairs)} pairs'
        if k in r['sections']:r['sections'][k].append(f'vs prior   {d:+.3f} s ({len(pairs)} pairs)')
        changes.append((abs(d),line));c['links'][line]=k
        if len(pairs)<3 or d>=-max(.025,1.5*mad) or sum(x<0 for x in deltas)<.7*len(pairs):continue
        exit_gain=3.6*median(a['v']+a['gain']-b['v']-b['gain'] for a,b in pairs)
        coast=median(b.get('coast',0)-a.get('coast',0) for a,b in pairs)
        slip=median(a.get('spin',0)-b.get('spin',0) for a,b in pairs)
        if slip>.02:continue
        gas=[b['gas']-a['gas'] for a,b in pairs if 'gas' in a and 'gas' in b]
        if len(gas)>=3 and median(gas)>.05 and exit_gain>1:tip=f'Throttle {median(gas):.2f} s earlier, exit +{exit_gain:.1f} km/h'
        elif coast>.05 and median(b.get('coast',0)/b['elapsed']-a.get('coast',0)/a['elapsed'] for a,b in pairs)>.025:tip=f'{coast:.2f} s less coasting'
        elif exit_gain>1:tip=f'Exit +{exit_gain:.1f} km/h'
        else:continue
        caption=line+'   ·   '+tip
        positives.append((-d,caption));c['links'][caption]=k
    c['positive']=[s for _,s in sorted(positives,reverse=True)[:2]]
    c['changes']=[s for _,s in sorted(changes,reverse=True)[:5]]

def pages(r):
    c=r.get('coach',{})
    balance=[];progress=[]
    if c.get('thermal'):balance+=['#Tread profile']+c['thermal']+['~Zone medians and riding time with valid temperatures. Warm-up requires 2 continuous seconds in range.']
    if c.get('recovery'):balance+=['#Recovery']+c['recovery']
    if c.get('load'):balance+=['#Matched load vs '+c['against']]+c['load']+['~Median lengths at similar speed and longitudinal acceleration. Negative means shorter.']
    if c.get('positive'):progress+=['#Worth repeating']+c['positive']+['~Observed together on matched passes. Both riding and setup can contribute.']
    if c.get('points'):
        a,b,d=c['points']
        progress+=[f"#Index {a+b+d:+.2f}   ·   vs "+c['against'],f'Pace {a:+.2f}   /   Consistency {b:+.2f}   /   Stability {d:+.2f}','~'+c['confidence']+'   ·   Points calculated in that order.']
        if len(c.get('history',[]))>1:progress.append(['history',c['history']])
    if c.get('changes'):progress+=['#Largest section differences']+c['changes']+['~Median time change on paired clean passes. Negative is faster. Sections run between timing gates.']
    links=c.get('links',{})
    return balance,[('section',links[v],v) if isinstance(v,str) and v in links else v for v in progress]

def baseline(r):
    c=r.get('coach',{});out=[]
    for k,v in c.get('style',{}).items():
        unit={'Corner lean':'°','Throttle opening':' %/s','Front brake':'%','Drive slip':'%'}.get(k,' mm/s')
        old=c.get('prior',{}).get(k)
        out.append(f'{k}    {v[0]:g} / {v[1]:g}{unit}'+(f'    ·    median {v[0]-old[0]:+g}{unit}' if old else ''))
    return ['~Median / 90th percentile during each activity. Changes compare run medians.']+out

def evaluate(ids,names,pairs):
    from dynamics import ISSUES
    out=[]
    names=names.split(', ')
    for j,i in enumerate(ids):
        selected=[(a,b) for a,b in pairs if i in a.get('targets',a['hits'])]
        title=(names[j] if j<len(names) else 'Trial')+'   ·   '+ISSUES[i]
        if len(selected)<3 or sum(i in a['hits'] for a,b in selected)<2:
            out.extend(['*'+title,f'Inconclusive   ·   {len(selected)} paired phases. Repeat at similar speed and load.'])
            continue
        def share(row):return min(1,row['hits'].get(i,0)/row['seconds'])
        old=sum(share(a) for a,b in selected)/len(selected)
        new=sum(share(b) for a,b in selected)/len(selected)
        if not old:continue
        diff=(new-old)/old
        verdict='Little change'
        if abs(diff)>=.2-1e-8:
            verdict=('Lower' if diff<0 else 'Higher') if len(ids)>1 else ('Retain for retest' if diff<0 else 'Revert for comparison')
        out.extend(['*'+title,f'{verdict}   ·   {old:.1%} → {new:.1%} symptom time across {len(selected)} pairs'])
    if len(ids)>1:out.append('~Combined test. Isolate one change before assigning credit.')
    else:out.append('~Symptom only. Check the pace verdict before keeping this setup.')
    return out

def expectation(f):
    from dynamics import ISSUES
    if f.get('manual'):return f.get('reference','')
    i=f['issue']
    watch={0:'exit speed',1:'stopping distance',2:'exit acceleration',4:'entry grip',5:'bump grip',
        6:'fork oscillation',7:'shock oscillation',8:'fork packing',9:'shock packing',11:'braking grip',
        16:'shock bottoming',17:'sag and entry grip',22:'fork reserve',23:'rear travel reserve',
        24:'fork bottoming',25:'drive out of slow corners',26:'limiter time',28:'turn-in effort',
        29:'bump grip',30:'sag and traction'}
    return 'Target   ·   Reduce '+ISSUES[i].lower()+'. Check '+watch.get(i,'pace at similar load')+'.'
