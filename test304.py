"""Offline Load setup regression. Extra paths optionally exercise the two user saves."""
from pathlib import Path
from unittest.mock import patch
import app,sys,tempfile,struct,hashlib
from engine import BMW_ID
root=app.tk.Tk(); root.geometry('900x670')
ui=app.App(root)
root.report_callback_exception=lambda t,v,tb: (_ for _ in ()).throw(v)
app.mb.showerror=lambda *args: (_ for _ in ()).throw(AssertionError(args))
def check(p,expected):
 original=p.read_bytes()
 with patch.object(app.fd,'askopenfilename',return_value=str(p)) as picker:
  ui.tools.invoke(0);root.update()
  picker.assert_called_once()
 assert ui.tab=='Garage' and ui.sock is None and ui.current is None
 for page in ('Garage','Balance','Overview'):
  if page=='Balance':ui.tools.invoke(7)
  else:ui.display(page)
  root.update()
  assert ui.tab==page
  s=ui.box.get('1.0','end') if page!='Overview' else ' '.join(ui.dash.itemcget(i,'text') for i in ui.dash.find_all() if ui.dash.type(i)=='text')
  for term in expected:assert term in s,(page,term,s[:300])
 assert original==p.read_bytes()
 print(p.name,expected,'OK')
pairs=[('SC1','95 °C','SC0','110 °C'),('SC2','90 °C','SCX','115 °C')]
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'untagged.stp'
 b=bytearray(244); b[:6]=bytes.fromhex('c85393451601'); b[6:6+len(BMW_ID)]=BMW_ID.encode()
 for ids,expected in zip([(2,2),(3,1),(200,1)],pairs+[('Unknown compound','SCX')]):
  struct.pack_into('<II',b,152,*ids);p.write_bytes(b); check(p,expected)
 for p,expected in zip(sys.argv[1:],pairs):check(Path(p),expected)
ui.close()
