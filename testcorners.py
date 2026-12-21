import unittest
from math import cos,sin,radians
from corners import group

def event(t,x,z,deg=0,p=None):
    a=radians(deg)
    return dict(start=t, point=(x,z), heading=(cos(a),sin(a)), position=p)

class CornerTests(unittest.TestCase):
    def test_endurance(self):
        events=[]
        # Three sections and issues, including corner entrance and exit. Another
        # approach passes within 9 m of the first but points the other way.
        for lap in range(57):
            for k,(x,z,angle,offset) in enumerate([(0,0,-42,0),(53,12,7,56),
                                                   (111,47,55,130),(0,9,145,300)]):
                e=event(lap*120+k*2,x+lap%4,z-lap%3,angle,.4+offset/5000)
                e.update(index=k, section=(k,k+1),seg=1,dist=lap*5000+offset)
                events.append(e)
        result=group(events,[])
        self.assertEqual(result,[[i for i in range(228) if i%4!=3],list(range(3,228,4))])
        self.assertEqual(group(events[::-1],[]),[[227-i for i in row] for row in result])
    def test_heading_and_wrap(self):
        e=[event(2,10,0,-179,.999), event(3,0,0,179,.002),event(4,2,1,0,.006)]
        self.assertEqual(group(e,[]),[[0,1],[2]])
    def test_different_positions(self):
        self.assertEqual(group([event(1,0,0,0,.12),event(2,2,0,12,.64)],[]),[[0],[1]])
    def test_partial(self):
        e=[dict(start=t,point=pt,position=-1) for t,pt in enumerate([(4,0),(7,8),(40,0)])]
        lines=[((0,0),(80,0)),((80,8),(0,8))]
        self.assertEqual(group(e,lines),[[0,2],[1]])
        self.assertEqual(group([],[]),[])
        self.assertEqual(group([{},dict(point=(float('nan'),1)),dict(point=(2,2))],[]),[[0],[1],[2]])
    def test_no_chaining(self):
        e=[event(x,x,0) for x in range(0,1100,20)]
        g=group(e,[])
        self.assertTrue(all((max(r)-min(r))*20<=145 for r in g))
        self.assertEqual(sorted(sum(g,[])),list(range(len(e))))

if __name__=='__main__':unittest.main()
