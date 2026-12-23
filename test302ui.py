import app,subprocess
from test302 import launches
root=app.tk.Tk(); ui=app.App(root)
root.geometry('940x680');root.update()
root.report_callback_exception=lambda t,v,tb: (_ for _ in ()).throw(v)
app.mb.showerror=lambda *a: (_ for _ in ()).throw(AssertionError(a))
ui.options();root.update()
dialog=root.grab_current()
assert dialog.winfo_height()<960
dialog.destroy()
r,rr,result=launches()
ui.show_run(r,rr,result);root.update()
subprocess.run(['import','-window',str(root.winfo_id()),'/tmp/launch302.png'],check=True)
assert '7 starts' in [ui.side.itemcget(i,'text') for i in ui.side.find_all() if ui.side.type(i)=='text']
ui.side.targets[0][4]();root.update()
assert 'Individual starts' in ui.box.get('1.0','end')
ui.close()
