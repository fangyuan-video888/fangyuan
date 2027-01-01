import tkinter as tk


def attach_text_menu(widget, placeholder=None):
    widget.configure(undo=True,autoseparators=True,maxundo=100)
    menu=tk.Menu(widget,tearoff=False)
    def action(name):
        widget.focus_set()
        try:
            if name=='全选':
                widget.tag_add('sel','1.0','end-1c');widget.mark_set('insert','end-1c')
            elif name=='清空':widget.delete('1.0','end')
            elif name=='撤销':widget.edit_undo()
            elif name=='粘贴':
                text=widget.clipboard_get()
                if widget.tag_ranges('sel'):widget.delete('sel.first','sel.last')
                widget.insert('insert',text)
                widget.see('insert')
            elif widget.tag_ranges('sel'):
                text=widget.get('sel.first','sel.last')
                widget.clipboard_clear();widget.clipboard_append(text)
                if name=='剪切':widget.delete('sel.first','sel.last')
        except tk.TclError:
            pass
    for name in ('粘贴','复制','剪切','全选','清空','撤销'):
        menu.add_command(label=name,command=lambda name=name:action(name))
    def popup(event):
        widget.focus_set()
        x=getattr(event,'x_root',widget.winfo_rootx()+12)
        y=getattr(event,'y_root',widget.winfo_rooty()+12)
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
        return 'break'
    for sequence in ('<Button-2>','<Button-3>'):
        widget.bind(sequence,popup)
        if placeholder is not None:placeholder.bind(sequence,popup)
    widget.bind('<Shift-F10>',popup)
    widget._context_menu=menu
    return menu
