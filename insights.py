"""Duration-weighted, road-filtered summaries. No sample trace."""
from collections import Counter
from statistics import median

def percentile(hist,q=.5):
    n=sum(hist.values())*q
    for value,seconds in sorted(hist.items()):
        n-=seconds
        if n<=0:return value

class Monitor:
    def __init__(self):
        self.heat=[Counter(),Counter()]
        self.steady={}
        self.stroke=[Counter(),Counter()]
    def feed(self,f,dt):
        if not (f.front_contact and f.rear_contact):return
        for i,v in enumerate(((f.front_left,f.front_mid,f.front_right),(f.rear_left,f.rear_mid,f.rear_right))):
            if all(0<x<250 for x in v):self.heat[i][round(median(v))]+=dt
        if not (0<f.fork_mm<1500 and 0<f.shock_mm<1500):return
        for hist,v in zip(self.stroke,(f.fork_mm,f.shock_mm)):hist[round(v)]+=dt
        if abs(f.lean)>8 or max(f.front_brake,f.rear_brake)>.03 or abs(f.az)>.12 or max(abs(f.fv),abs(f.rv))>18 or abs(f.pitchrate)>4 or abs(f.pitchrel)>20:return
        band=int(f.speed*3.6//20)*20
        row=self.steady.setdefault(band,[Counter(),Counter(),Counter()])
        for hist,v in zip(row,(f.pitchrel,f.fork_mm,f.shock_mm)):hist[round(v,1)]+=dt

def targets_for(rec):
    from benchmark import tires
    return [temp for _,temp in tires(rec)]

def tires_for(rec):
    targets=targets_for(rec)
    road=rec.session.selected
    return tire_stats(targets,road.monitor.heat,road.profile.ranges)

def tire_stats(targets,heat,ranges):
    tires=[]
    for name,h,t in zip(('Front','Rear'),heat,targets):
        total=sum(h.values())
        if not total:tires.append((name,'No tread data','',None));continue
        peak=max(h)
        if not t:tires.append((name,'Target unset',f'Peak {peak} °C',None));continue
        at=sum(s for x,s in h.items() if abs(x-t)<=5)
        bank=ranges[len(tires)]
        warm=bank.get(t,bank[None])[3] is not None
        state='Reached' if warm else 'Briefly in range' if at else 'Below' if peak<t-5 else 'Above' if min(h)>t+5 else 'No sustained contact'
        tires.append((name,state,f'{t:g} ±5 °C   ·   peak {peak} °C   ·   {at:.1f} s in range',at/total))
    return tires
def attach(rec,r):
    from performance import audit
    tires=tires_for(rec)
    r['coverage']=rec.session.selected.coverage
    m=rec.session.selected.monitor
    laps=[x['time'] for x in audit(rec.session) if not x['reason']]
    pace=median(laps) if laps else None
    scatter=median(abs(t-pace) for t in laps) if len(laps)>=2 else None
    bands={k:[percentile(h) for h in row] for k,row in m.steady.items() if sum(row[0].values())>=1}
    habits=[]
    for mode,flags in [('drive',{0,2,15,16,19}),('brake',{1,3,13,14,18})]:
        rows=[x for x in r['episodes'] if x['mode']==mode and x['seconds']>=.4]
        habits.append((sum(not flags.intersection(x['hits']) for x in rows),len(rows)))
    mem=rec.net.memory
    weather=rec.session.prev.weather if rec.session.prev else None
    from benchmark import tires as specs
    r['rubber']=specs(rec)
    if rec.auto and not rec.base:
        profile=rec.session.selected.profile
        r['pending_heat']=(m.heat,profile.ranges,profile.zones,rec.compounds,rec.targets)
    key=(rec.model.casefold(),rec.track.casefold(),tuple(r['roads']),weather,r['rubber'])
    history=[x for x in getattr(mem,'history',[]) if x['key']==key] if rec.track and rec.model else []
    sag=rec.sag
    refs=[next((x['sag'][i] for x in history if x['sag'][i] is not None),None) for i in range(2)]
    delta=[v-ref if v is not None and ref is not None else None for v,ref in zip(sag,refs)]
    cur=dict(pace=pace,scatter=scatter,key=key,name=rec.live_name or (rec.path.name if rec.path else 'Run'),sag=sag,bands=bands,habits=habits,
             fuel=rec.session.prev.fuel if rec.session.prev else 0)
    r['balance']=dict(targets=targets_for(rec),tires=tires,cur=cur,history=history[-4:],sag_delta=delta,
        lengths=[percentile(hist,.05) for hist in m.stroke])
    if rec.confirmed and rec.track and not rec.conflicting_bike and r['moving_s']>=5 and r['roads'] and (rec.session.roads or max(rec.session.distance.values(),default=0)>=.8*sum(rec.session.distance.values())):
        mem.history=(getattr(mem,'history',[])+[cur])[-24:]

def matched_tires(rec,r):
    import benchmark,coach
    if 'pending_heat' not in r:return
    heat,ranges,zones,rec.compounds,rec.targets=r.pop('pending_heat')
    r['rubber']=benchmark.tires(rec)
    targets=targets_for(rec)
    r['balance'].update(targets=targets,tires=tire_stats(targets,heat,ranges))
    r['coach']['thermal']=coach.thermal_lines(r,ranges,zones)
    if r.get('rides'):r['rides'][-1]['tires']=r['rubber']

def tireline(r):
    if 'balance' not in r:return ''
    return 'Tires    '+ '     /     '.join(n+'  '+s for n,s,_,_ in r['balance']['tires'])

def scatter_ready(a,b):
    return a['scatter'] is not None and b['scatter'] is not None
def pages(r):
    b=r.get('balance')
    if not b:return ['#Earlier session','Record a new run for chassis and tire measurements.']+r.get('context',[]),[]
    cur=b['cur'];hist=b['history']
    lines=['#Tire temperature']
    for end,(name,temp) in zip(('Front','Rear'),r.get('rubber',())):
        lines.append('~'+end+'   ·   '+(f'{name}   {temp:g} °C' if temp else 'Unknown compound   ·   Set in Run settings'))
    for n,state,detail,share in b['tires']:
        lines.append('*'+n+'   ·   '+state+'     '+detail)
        if share is not None:lines.append(['share',share,'Time in range'])
    lines+=['~Median of three tread zones. Edit targets in Options for your compound.','#Rider sag   /   garage']
    if cur['sag']==[None,None]:lines.append('Enter rider sag in Options before each run to track drift.')
    else:
        for n,v,d in zip(('Front','Rear'),cur['sag'],b['sag_delta']):
            if v is not None:lines.append(f'{n}    {v:g} mm   ·   '+('First measurement' if d is None else f'{d:+.1f} mm vs reference'))
    if any(d is not None and abs(d)>=2 for d in b['sag_delta']):lines.append('*Sag changed by at least 2 mm. Recheck preload before testing spring changes.')
    if any(f.get('pair') or f['issue'] in (17,30) for f,t,v in r.get('trials',[])):lines.append('*Recheck both sag values with the rider after changing springs or preload.')
    for label,(total,ready) in zip(('Fork under braking','Shock under power'),r.get('coverage',())):
        if total:lines.append(f'~{label}    {ready}/{total} phases with a neutral reference')
    lines+=['#Chassis   /   steady straights']
    bandrows=cur['bands']
    if bandrows:
        band=max(bandrows,key=lambda k:(sum(k in h['bands'] for h in hist),-abs(110-k)))
        p,f,s=bandrows[band]
        lines.append(f'{band}–{band+20} km/h    ·    Pitch {p:+.1f}°    ·    Fork {f:g} mm    ·    Shock {s:g} mm')
        matches=[h for h in hist if band in h['bands'] and abs(cur['fuel']-h['fuel'])<=4]
        if matches:
            prev=matches[-1];pp,pf,ps=prev['bands'][band]
            lines.append(f"*vs {prev['name']}    {p-pp:+.1f}°    /    fork {f-pf:+.1f} mm    /    shock {s-ps:+.1f} mm")
            lines.append('~Pitch by run    '+'  →  '.join(f"{h['bands'][band][0]:+.1f}°" for h in matches+[cur]))
        else:lines.append('~Reference recorded. Repeat at a similar speed and fuel load.')
    else:lines.append('Need 1 s of steady upright riding in one speed band.')
    lines+=['~Pitch is relative to the road. Moving lengths are separate from garage sag.','#Suspension   /   heavy compression']
    for n,v,limit in zip(('Fork','Shock'),b['lengths'],r['limits']):
        if v is None:continue
        lines.append(f'{n}    {v:g} mm short-end length'+(f'   ·   {v-limit:+.1f} mm from limit' if limit else '   ·   limit unset'))
    lines.append('~5th percentile length. Set limits in Options to check remaining travel.')
    trends=['#Riding trends']
    runs=[x for x in hist+[cur] if x.get('pace')]
    if len(runs)>1 and cur['pace']:
        trends.append('*Median lap time   /   recent runs')
        for x in runs:
            t=x['pace']
            trends.append(f"{x['name']}    {int(t//60)}:{t%60:06.3f}"+(f"   ·   MAD {x['scatter']:.3f} s" if x['scatter'] is not None else ''))
        prev=runs[-2]
        if scatter_ready(cur,prev) and cur['scatter']+.05<prev['scatter'] and cur['pace']<=prev['pace']+.05:
            trends.append('*Tighter lap spread while holding pace. Keep those reference points.')
    for i,(title,tip) in enumerate([('Drive without slip or lift','Try opening the throttle more progressively as lean decreases.'),('Braking without slip or rear lift','Build brake pressure progressively and check downshift timing.')]):
        good,n=cur['habits'][i]
        if not n:trends.append('~'+title+'   ·   No qualifying phases');continue
        trends+=['*'+title+f'    {good}/{n}',['share',good/n,'Clean phases']]
        prior=[h for h in hist if h['habits'][i][1]>=3]
        if prior and n>=3:
            a,c=prior[-1]['habits'][i];change=good/n-a/c
            trends.append(f"{change*100:+.0f} percentage points vs {prior[-1]['name']}")
            if change>.05:trends.append('~More clean phases. Repeat those inputs and check pace.')
        if good<n:trends.append('~'+tip)
    trends+=['~Phases ≥0.4 s. Compare at similar pace. Bike settings and riding both affect these rates.']
    return lines,trends


def locate(f,report):
    # Cluster same-direction approaches in 30 m cells. Keep separate passes,
    # not a separate vote for each bump within one braking zone.
    from math import hypot
    from collections import defaultdict
    events=report['events']
    relevant=[(j,e) for j,e in enumerate(events) if e['index']==f['issue'] and e['start'] in f['event_ids']]
    if not relevant:return
    bins=defaultdict(list);groups=[]
    for j,e in relevant:
        x,z=e['point'];u,v=e.get('heading',(0,0));a,b=int(x//30),int(z//30)
        possible=[]
        for ax in range(a-1,a+2):
            for az in range(b-1,b+2):
                for k in bins[ax,az]:
                    ref=events[groups[k][0]]
                    xx,zz=ref['point'];uu,vv=ref.get('heading',(0,0))
                    d=hypot(xx-x,zz-z)
                    if d<=30 and (not (u or v) or u*uu+v*vv>=.8):possible.append((d,k))
        if not possible:
            bins[a,b].append(len(groups));groups.append([j])
        else:
            group=groups[min(possible)[1]]
            if e['start']-events[group[-1]]['start']>6:group.append(j)
    best=max(groups,key=lambda g:(len(g),sum(events[j]['duration'] for j in g)))
    f['focus']=max(best,key=lambda j:events[j]['duration'])
    f['returns']=len(best)
    f['episodes']={e['episode'] for j,e in relevant if 'episode' in e}
    i=f['issue']
    if i in (0,1,16):
        target=report.get('balance',{}).get('targets',[None,None])[1]
        temps=[e['tread'][1] for j,e in relevant if 0<e.get('tread',(0,0))[1]<250]
        if target and temps and len(temps)==len(relevant) and sum(v<target-5 for v in temps)*2>=len(temps) and max(temps)>=target-5:
            f.update(cold=f'{sum(v<target-5 for v in temps)}/{len(temps)} events began cold. Repeat with warm tires.',confidence='Low',auto=False,size=1)
        if target and temps and len(temps)==len(relevant) and max(temps)<target-5:
            f.update(cold=f'Rear tread was below target in all {len(temps)} events (peak {max(temps):.0f} °C). Retest warm.',confidence='Low',auto=False,size=1)
