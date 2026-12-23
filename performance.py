"""Live RAM-only index with clean-lap comparisons."""
from statistics import median
from math import isfinite
from timing import stamp

def audit(session):
    timing=session.timing
    previous=timing.start
    results=[]
    if previous is None:return results
    roads=session.road_ids
    for j,m in enumerate(timing.marks):
        elapsed=m['time']-previous['time']
        duration=m['duration'] or elapsed
        official=bool(m.get('official'))
        label=m.get('lap_number',m['number']-1)
        source='GP Bikes' if official else 'Position' if m['wrap'] else 'S/F'
        reason=''
        start=m['time']-duration
        surfaces=m['surfaces']
        span=sum(surfaces.values())
        off=sum(t for ids,t in surfaces.items() if not ids<=roads)
        if m.get('invalid'):reason='Invalidated by GP Bikes'
        elif official and not m['duration']:reason='Invalid lap time'
        elif not j and not official and not (m['wrap'] and 0<=previous['pos']<.002):
            reason='Opening crossing'
        elif duration>elapsed+.5:reason='Recording started mid-lap or crossing missed'
        elif not 10<duration<3600:reason='No usable lap time'
        elif any(start-.25<=c<=m['time']+2 for c in session.crashes):reason='Crash or pre-crash interval'
        elif m['pit']:reason='Pit limiter active'
        elif m['jump']:reason='Position reset'
        elif m['gap']>2 or m['missing']>duration*.05:reason='Telemetry gap (%.2f s max)'%m['gap']
        elif not span or not roads:reason='No surface data'
        elif off and (session.roads or not official or off>min(3,span*.05)):
            reason=f'{off:.2f} s outside road IDs {sorted(roads)}'
        elif previous['weather'] is not None and m['weather'] is not None and previous['weather']!=m['weather']:reason='Weather change'
        elif previous['fuel']+.3<m['fuel']:reason='Refueled'
        elif not official and abs(previous.get('dist',0)-m['dist'])<100:reason='No complete circuit'
        results.append(dict(number=label if label>0 else j+1,source=source,reason=reason,
            time=duration,end=m['time'],fuel=previous['fuel'],weather=previous['weather'] if previous['weather'] is not None else m['weather'],
            temp=previous['temp'] if previous['temp'] is not None else m['temp'],off=off))
        previous=m
    return results

def lap_lines(rows):
    lines=['*Lap review']
    if not rows:return lines+['No finish packets or position wraps yet. Check info = 1 in proxy_udp.ini.']
    for x in rows:
        reason=x['reason']
        if reason=='Opening crossing':lines.append('~Opening S/F crossing   ·   Timing started');continue
        verdict=reason or 'Counted'
        if not reason and x['off']:verdict+=f"   ·   {x['off']:.2f} s filtered from tuning"
        lines.append(f"L{x['number']}    {stamp(x['time'])}    /    {x['source']}    ·    {verdict}")
    return lines

def exposure(session,rows,live):
    # RAM totals only. A sample with several simultaneous symptoms counts once.
    ids=[i for i,row in enumerate(rows) if not row['reason']]
    current=len(rows)
    start=session.timing.marks[-1]['time'] if rows else float('-inf')
    if (live or not ids) and not any(t>=start for t in session.crashes):
        ids.append(current)
    totals=session.selected.quality
    moving=sum(totals.get(i,(0,0))[0] for i in ids)
    affected=sum(totals.get(i,(0,0))[1] for i in ids)
    # Ten neutral seconds soften the influence of short early transients.
    return .1*affected/(moving+10),moving,affected

def pace_signal(old,new,old_mad,new_mad):
    """Symmetric practical threshold for median lap pace, independent of index penalties."""
    noise=max(.1,.001*max(old,new),1.5*max(old_mad,new_mad))
    gain=old-new
    return gain,noise,'Within variation' if abs(gain)<=noise else ('Improved' if gain>0 else 'Worse')

def trial_signal(pace,old,new):
    # A direction requires support from both pace and the measured symptom.
    if old>0 and new<=.8*old and pace=='Improved':return 'keep'
    if old>0 and new>=1.2*old and pace=='Worse':return 'review'
    return 'retest'

def trial_check(r,last,current,noise):
    # A reduction relative to one file cannot be combined with pace from another.
    if not r.get('trialbase') or r['trialbase']!=last.get('digest') or not r.get('chart'):return
    if min(last['n'],current['n'])<3 or not last.get('pace'):return
    _,old,new=r['chart']
    if old<=0:return
    delta=current['pace']-last['pace']
    pace='Within variation' if abs(delta)<=noise else ('Improved' if delta<0 else 'Worse')
    signal=trial_signal(pace,old,new)
    reason=f"Median lap {delta:+.3f} s vs {last['name']}    ·    Symptom time {old:.1%} → {new:.1%}"
    if new<=.8*old and delta>noise:
        r['decision']=['Retest   ·   Fewer symptoms, slower laps',reason,'Repeat the previous setup at similar fuel before making another change.']
    elif new>=1.2*old and delta< -noise:
        r['decision']=['Retest   ·   Faster laps, more symptoms',reason,'Compare the same corners before keeping this setup.']
    elif signal=='keep':
        r['decision']=['Promising   ·   Faster laps, fewer symptoms',reason,'Repeat this pace to confirm the gain.']
    elif signal=='review':
        r['decision']=['Recheck the previous setup',reason,'Pace and symptom time both worsened.']
    elif new<=.8*old:
        r['decision']=['Fewer symptoms   ·   Pace within variation',reason,'Repeat under similar conditions to check pace.']

class Index:
    def __init__(self):
        self.base=self.last=self.best=None
    def report(self,rec,r,live=False):
        rows=r['audit']=audit(rec.session)
        r['lap_lines']=lap_lines(rows)
        laps=[x for x in rows if not x['reason']]
        n=len(laps)
        penalty,moving,affected=exposure(rec.session,rows,live)
        detail=f'~{affected:.1f} s flagged / {moving:.1f} s moving   ·   {100*penalty:.2f}% stability penalty'
        def result(score,status,summary,*extra):
            r['index']=score
            r['comparison_status']=status
            return [f'#Setup Index   {score:.2f}    ·    {status}',summary,detail,*extra]
        if rec.conflicting_bike:
            return ['#Setup Index   ·   Identity changed','~Start a new run for the current setup.']
        if not n:
            summary='Waiting for riding data.' if not moving else 'Stability only   ·   The first clean lap adds pace.'
            if not live:summary='No clean lap. Stability only, excluded from comparisons.'
            if not rows and not live and (not rec.track or not rec.reported_setup):summary+=' Check info = 1.'
            return result(100/(1+penalty),'Provisional',summary)
        times=[x['time'] for x in laps]
        pace=median(times)
        scatter=median(abs(t-pace) for t in times)
        cost=(pace+.5*scatter)*(1+penalty)
        summary=f"{n} clean lap{'s' if n!=1 else ''}   ·   Median {stamp(pace)}   ·   MAD {scatter:.3f} s"
        weather={x['weather'] for x in laps}-{None}
        temps=[x['temp'] for x in laps]
        temp=median(temps) if all(t is not None and isfinite(t) for t in temps) else None
        fuel=median(x['fuel'] for x in laps)
        from benchmark import tires
        key=(rec.model,rec.track,tuple(r['roads']),next(iter(weather),None),tires(rec))
        base=self.base if self.base and self.base['key'][:2]==key[:2] else None
        if base and (base.get('format')!=3 or base['n']<3):
            base=None
        if not rec.track or not rec.model or not rec.reported_setup or not r.get('eligible'):
            return result(100*pace/cost,'Run only',summary,'~No comparison saved. Check setup identity and info = 1.')
        if len(weather)>1 or (base and any(
            ref['key']!=key or abs(ref['fuel']-fuel)>4 or (temp is None)!=(ref['temp'] is None)
            or (temp is not None and abs(ref['temp']-temp)>6) for ref in (base,self.last,self.best))):
            return result(100*pace/cost,'Conditions differ',summary,'~Run only. Check tires, weather, road, fuel and track temperature.')
        name=rec.live_name if rec.conflict or rec.path is None else rec.path.name
        from hashlib import sha256
        fingerprint=sha256(rec.base).hexdigest() if rec.base and not rec.conflict else None
        entry=dict(format=3,name=name,cost=cost,spread=scatter,key=key,fuel=fuel,temp=temp,n=n,pace=pace,digest=fingerprint)
        previous=self.last if base else None
        if not base:
            base=dict(entry,cost=cost if n>=3 and not live else times[0])
            verdict='Baseline' if not live and n>=3 else 'Provisional'
            line='Reference set at 100.' if verdict=='Baseline' else 'Three clean laps set the reference when the run ends.'
            best=entry
        else:
            gain,noise,verdict=pace_signal(self.last['pace'],pace,self.last['spread'],scatter)
            if not live:trial_check(r,self.last,entry,noise)
            if min(n,self.last['n'])<3:verdict='Early comparison'
            if r.get('ab_status'):
                # A retry can follow an inconclusive B. The explicit A remains
                # the pace reference instead of the last attempted B.
                verdict=r['ab_status']
            line=f"vs {self.last['name']}   {gain:+.3f} s median pace gain   /   threshold ±{noise:.3f} s"
            if r.get('ab_status'):line=r['comparison'].splitlines()[0]
            best=min(self.best,entry,key=lambda e:e['cost'])
        if not live:
            import coach
            coach.compare(rec,r,entry,previous,base,penalty)
            if n>=3:self.base,self.last,self.best=base,entry,best
            elif self.base is None:self.last=entry
        if verdict=='Provisional':return result(100*base['cost']/cost,verdict,summary,line)
        return result(100*base['cost']/cost,verdict,summary,line,
            f"~100 = reference adjusted time {stamp(base['cost'])}   /   Best run {100*base['cost']/best['cost']:.2f}",
            '~Adjusted time = (median + ½ MAD) × (1 + stability penalty).')

def preview(index,rec):
    r=dict(eligible=not rec.conflicting_bike,roads=sorted(rec.session.road_ids))
    return index.report(rec,r,live=True),r

def badge(assessment,r):
    return f"{r['index']:.2f}" if 'index' in r else 'Check run'
