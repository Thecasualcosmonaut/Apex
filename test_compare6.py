from types import SimpleNamespace
from pathlib import Path
from unittest import TestCase,main

from engine import Recording
from performance import trial_check,pace_signal


def compare(b_laps=(0,1,2),pace=119920,temp=115):
    comparison={}
    for n,t in enumerate([120000,pace]):
        x=SimpleNamespace(laps={i:t for i in range(3)},lap_info={i:((i+1)*120,None) for i in range(3)},track='demo',model='demo',base=bytes([n]),trial=bytes([1-n]),path=Path('test'),altpath='other',comparison=comparison)
        passes=[dict(id=1,end=2,until=3,gear=2,v=30,lean=35,request=.7,fuel=4,temp=temp if n else 115,weather=0,track_temp=35,start=120*i+10,window=4-.08*n,hits={0} if not n else set()) for i in (b_laps if n else range(3))]
        r=dict(roads=[1],passes=passes,gates=[],rubber=(('SC1',95),('SCX',115)))
        msg=Recording.compare(x,r)
    return msg,r


class Comparison(TestCase):
    def test_compare(self):
        for runs in [(0,),(0,0,0)]:
            msg,r=compare(runs,119500)
            assert '1 matched section' in r['comparison'] and 'winner' not in r
        msg,r=compare()
        assert 'Within variation' in msg and 'winner' not in r
        msg,r=compare(pace=119500)
        assert r['winner']=='B'
        msg,r=compare(pace=119500,temp=105)
        assert '0 matched section' in r['comparison'] and 'winner' not in r


    def test_auto(self):
        gain,noise,status=pace_signal(120,119.92,0,0)
        assert status=='Within variation' and noise==.12
        r=dict(trialbase='a',chart=['compare',.2,.05])
        trial_check(r,dict(digest='a',n=3,pace=120,name='A'),dict(n=3,pace=119.92),noise)
        assert 'within variation' in r['decision'][0].lower()


if __name__=='__main__':main()
