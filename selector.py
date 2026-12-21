"""Evidence-based trial sizes, bounded to three independent channels."""
def dose(f):
    # Require stronger evidence for larger interventions. This is a trial
    # size, not a fitted estimate of seconds gained per click.
    if "size" in f:return f["size"]
    if f.get("incident"):return 1
    support=min(f['affected'],f['total']-f['affected'])
    ratio=f['loss']/max(.03,f['noise'])
    if f['confounded']>0:return 1
    if support>=5 and ratio>=5 and f['loss']>=.25:return 3
    if support>=3 and ratio>=3 and f['loss']>=.12:return 2
    return 1
from adapt import Memory
class Selector:
    def __init__(self):
        self.memory=Memory()
    def choose(self,findings,allowed,cap):
        groups={0:'drive',2:'drive',16:'shock compression',1:'engine',3:'brake',4:'oil',5:'shock compression',6:'fork rebound',7:'shock rebound',8:'fork rebound',9:'shock rebound',11:'fork compression',22:'fork compression',23:'shock compression',24:'oil',25:'drive',26:'drive',27:'drive',17:'fork preload',28:'steering',29:'shock compression',30:'rear preload'}
        chosen=[];used=set();gates=set()
        def rank(f):
            # Keep timed loss and incident severity on separate scales.
            support=f.get('similar',f.get('affected',1))
            repeat=min(1,support/4)
            location=min(1,max(0,f.get('returns',1)-1)/3)
            quality=(.6+.25*repeat+.15*location)*(1-.5*f.get('confounded',0))
            caution=bool(f.get('input_note') or f.get('sag_warning') or f.get('cold') or f.get('past',0)<0)
            return (caution,f.get('confidence')=='Low',f.get('incident',False),-quality*f['score'])

        for f in sorted(findings,key=rank):
            i=f['issue']
            if f['score']<=0 or i not in allowed or i not in groups or groups[i] in used or (f['gate'] is not None and f['gate'] in gates) or f['confounded']>.5:continue
            key='paired fork' if f.get('pair') else groups[i]
            if key in used:continue
            phases=f.get('episodes',set())
            if any(len(phases & o.get('episodes',set()))>=max(2,.75*min(len(phases),len(o.get('episodes',set())))) for o in chosen):continue
            chosen.append(f);used.add(key);used.add(groups[i]);gates.add(f['gate'])
            if len(chosen)>=cap:break
        return chosen
