import app
from test306 import ride
root=app.tk.Tk()
ui=app.App(root)
root.report_callback_exception=lambda t,v,tb: (_ for _ in ()).throw(v)
app.mb.showerror=lambda *a: (_ for _ in ()).throw(AssertionError(a))
ui.show_run(*ride())
ui.display('Incidents')
root.update()
assert ui.map.timer.winfo_ismapped()
ui.map.timer.invoke()
root.update()
w=ui.map.timing_window
_,table,c=w.winfo_children()
def select(i):
    gates=[j for j in c.find_all() if c.type(j)=='oval']
    x,y,a,b=c.coords(gates[i])
    c.event_generate('<Button-1>',x=int((x+a)/2),y=int((y+b)/2))
    root.update()
select(1)
select(3)
print(table.get(0,'end'))
assert '7.360s' in table.get(1) and '6.900s' in table.get(2)
c.event_generate('<MouseWheel>',delta=120,x=20,y=40)
root.update()
ui.map.set_bench([])
assert not w.winfo_exists()
root.destroy()
