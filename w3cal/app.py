"""Three quiet steps, a reserved action bar, and native-resolution labels."""
from .i18n import msg,translate,LANGUAGES,load_language,save_language,project_kelvin
import json,os,queue,threading,traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,font as tkfont
import numpy as np
from PIL import Image,ImageTk
from .display import enable_dpi_awareness,window_dpi,work_area
from .photos import read_mpo,auto_corners,homography,project
from .calibration import calibrate
from .comparison import draw_canvas
from .exporter import export,preview_image
from . import __version__

BG='#f4f6f9';INK='#17263b';MUTED='#526278';BLUE='#245bd6'
LIGHTS=['仅对齐左右眼','2800 K','3200 K','4000 K','4500 K','5000 K','5500 K','5600 K','6500 K','7500 K']

class StatusVar(tk.StringVar):
    def __init__(self,app,value):
        self.app=app;self.message=value
        super().__init__(master=app,value=translate(value,app.language))
    def set(self,value):
        self.message=value;super().set(translate(value,self.app.language))

class App(tk.Tk):
    def __init__(self,ui_scale=None,language=None,preferences_path=None):
        enable_dpi_awareness();super().__init__()
        self.preferences_path=preferences_path;self.language=language or load_language(preferences_path)
        if self.language not in LANGUAGES:raise ValueError('Unsupported language')
        self.title(self.t('W3 左右眼校色 · {0}', __version__));self.configure(bg=BG)
        self._forced_scale=ui_scale;self.scale=ui_scale or window_dpi(self)/96
        self.shots=[];self.result=None;self.stage=0;self.busy=False;self.pick=None;self.last_output=None
        self.events=queue.Queue();self.controls=[];self.photo_refs=[];self.viewmaps=[]
        self._draw_job=None;self._drain_job=None;self.last_error=''
        self.kelvin=tk.StringVar(value=self.t(LIGHTS[0]));self.version=tk.StringVar(value='1.22')
        self.destination=tk.StringVar(value=str(Path.home()/'Documents'/self.t('W3校色输出')))
        self.status=StatusVar(self,self.t('添加同一台相机的 MPO 色卡照片。'))
        self._style()
        x,y,w,h=work_area(self);ww=min(self.dp(1120),w-self.dp(32));hh=min(self.dp(800),h-self.dp(44))
        self.geometry(f'{ww}x{hh}+{x+(w-ww)//2}+{y+(h-hh)//2}')
        self.minsize(min(self.dp(760),ww),min(self.dp(540),hh))
        self.columnconfigure(0,weight=1);self.rowconfigure(2,weight=1)
        self._build_ui();self.show_stage(0);self.bind('<Configure>',self.resized);self._drain_job=self.after(100,self.drain)
        self.protocol('WM_DELETE_WINDOW',self.close)

    def t(self,key,*values):return msg(key,*values,language=self.language)
    def _build_ui(self):
        self.header=ttk.Frame(self,padding=(self.dp(22),self.dp(16),self.dp(22),self.dp(10)))
        self.header.grid(row=0,column=0,sticky='ew');self.header.columnconfigure(0,weight=1)
        ttk.Label(self.header,text=self.t('W3 左右眼校色'),style='Title.TLabel').grid(row=0,column=0,sticky='w')
        self.language_var=tk.StringVar(value=LANGUAGES[self.language])
        self.language_box=self.combo(self.header,self.language_var,width=8,values=list(LANGUAGES.values()))
        self.language_box.grid(row=0,column=1,padx=self.dp(10))
        self.language_box.bind('<<ComboboxSelected>>',lambda e:self.set_language(next(k for k,v in LANGUAGES.items() if v==self.language_var.get())))
        more=ttk.Menubutton(self.header,text=self.t('更多'));more.grid(row=0,column=2)
        menu=tk.Menu(more,tearoff=False);more['menu']=menu
        for label,command in [(self.t('打开项目…'),self.open_project),(self.t('保存项目…'),self.save_project),(self.t('样片信息'),self.photo_info),(self.t('使用帮助'),self.help)]:menu.add_command(label=label,command=command)
        self.controls.append((more,'normal'))
        nav=ttk.Frame(self,padding=(self.dp(18),0));nav.grid(row=1,column=0,sticky='ew');self.nav=[]
        for i,label in enumerate((self.t('1  色卡定位'),self.t('2  颜色对比'),self.t('3  生成固件'))):
            nav.columnconfigure(i,weight=1);b=self.button(nav,label,lambda n=i:self.show_stage(n));b.grid(row=0,column=i,sticky='ew',padx=self.dp(3),pady=self.dp(4));self.nav.append(b)
        self.body=ttk.Frame(self,padding=(self.dp(18),self.dp(10)));self.body.grid(row=2,column=0,sticky='nsew');self.body.rowconfigure(0,weight=1);self.body.columnconfigure(0,weight=1)
        self.pages=[ttk.Frame(self.body)for _ in range(3)]
        for page in self.pages:page.grid(row=0,column=0,sticky='nsew')
        self._input_page();self._preview_page();self._output_page()
        # A separate grid row owns the action bar; a tall image cannot cover it.
        self.footer=ttk.Frame(self,padding=(self.dp(22),self.dp(12)));self.footer.grid(row=3,column=0,sticky='ew');self.footer.columnconfigure(0,weight=1)
        self.status_label=ttk.Label(self.footer,textvariable=self.status,style='Muted.TLabel');self.status_label.grid(row=0,column=0,sticky='w')
        self.progress=ttk.Progressbar(self.footer,mode='indeterminate',length=self.dp(100));self.progress.grid(row=1,column=0,sticky='w',pady=(self.dp(4),0));self.progress.grid_remove()
        self.primary=ttk.Button(self.footer,style='Primary.TButton',command=self.primary_action);self.primary.grid(row=0,column=1,rowspan=2,sticky='e',padx=(self.dp(16),0))
    def set_language(self,language,persist=True):
        if self.busy or language==self.language:return
        if language not in LANGUAGES:raise ValueError('Unsupported language')
        stage=self.stage;selected=self.list.current();preview=self.preview_list.current()
        status=self.status.message;temperature=project_kelvin(self.kelvin.get());pick=self.pick
        self.language=language;self.title(self.t('W3 左右眼校色 · {0}',__version__))
        self.kelvin.set(self.t(LIGHTS[0]) if temperature is None else f'{temperature} K')
        if self._draw_job:self.after_cancel(self._draw_job);self._draw_job=None
        # Keep the model, geometry, selected sample and output path; rebuild labels only.
        for widget in list(self.winfo_children()):widget.destroy()
        self.controls=[];self._build_ui()
        self.list.configure(values=[s['name'] for s in self.shots])
        if selected>=0:self.list.current(selected)
        self.select();self.pick=pick
        if self.result:
            self.preview_list.configure(values=[s['name'] for s in self.shots]);self.preview_list.current(max(0,preview))
        self.config_button.configure(text=self.t('固件 {0} · 设置',self.version.get()))
        if self.last_output:self.export_label.configure(text=self.t('已生成\n{0}',self.last_output))
        self.status.set(status);self.show_stage(stage)
        if persist:
            try:save_language(language,self.preferences_path)
            except OSError as error:messagebox.showwarning(self.t('更多'),self.t('语言设置未保存：{0}',error),parent=self)

    def dp(self,n):return max(1,round(n*self.scale))
    def _style(self):
        self.tk.call('tk','scaling',self.scale*96/72)
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont'):
            tkfont.nametofont(name).configure(family='Microsoft YaHei UI',size=11)
        self.style=ttk.Style(self);self.style.theme_use('clam')
        self.style.configure('.',font=('Microsoft YaHei UI',11),background=BG,foreground=INK)
        self.style.configure('TFrame',background=BG)
        self.style.configure('TButton',padding=(self.dp(14),self.dp(10)),borderwidth=0,background='#e7edf5',foreground=INK)
        self.style.map('TButton',background=[('active','#dbe5f3'),('disabled','#edf0f4')],foreground=[('disabled','#718096')])
        self.style.configure('Primary.TButton',background=BLUE,foreground='white',padding=(self.dp(24),self.dp(12)))
        self.style.map('Primary.TButton',background=[('disabled','#b6c4da'),('active','#1747b2')],foreground=[('disabled','#f8fafc')])
        self.style.configure('Selected.TButton',background='#dde8fc',foreground='#1647a9')
        self.style.configure('Title.TLabel',font=('Microsoft YaHei UI',19,'bold'))
        self.style.configure('Heading.TLabel',font=('Microsoft YaHei UI',14,'bold'))
        self.style.configure('Muted.TLabel',foreground=MUTED)
        self.style.configure('TCombobox',padding=self.dp(6));self.style.configure('TEntry',padding=self.dp(7))
        self.style.configure('TMenubutton',padding=(self.dp(12),self.dp(9)),borderwidth=0)
    def button(self,parent,text,command):
        b=ttk.Button(parent,text=text,command=command);self.controls.append((b,'normal'));return b
    def combo(self,parent,var=None,width=24,values=()):
        b=ttk.Combobox(parent,textvariable=var,width=width,values=values,state='readonly');self.controls.append((b,'readonly'));return b
    def _input_page(self):
        p=self.pages[0];p.columnconfigure(0,weight=1);p.rowconfigure(2,weight=1)
        toolbar=ttk.Frame(p);toolbar.grid(row=0,column=0,sticky='ew',pady=(0,self.dp(10)));toolbar.columnconfigure(1,weight=1)
        self.button(toolbar,self.t('添加照片'),self.add).grid(row=0,column=0)
        self.list=self.combo(toolbar,width=16);self.list.grid(row=0,column=1,sticky='ew',padx=self.dp(12));self.list.bind('<<ComboboxSelected>>',self.select)
        ttk.Label(toolbar,text=self.t('光源'),style='Muted.TLabel').grid(row=0,column=2,padx=(self.dp(10),self.dp(8)))
        lamp=self.combo(toolbar,self.kelvin,width=17,values=[self.t(LIGHTS[0])]+LIGHTS[1:]);lamp.grid(row=0,column=3);lamp.bind('<<ComboboxSelected>>',lambda e:self.invalidate())
        self.input_hint=ttk.Label(p,text=self.t('导入后自动识别色卡。'),style='Muted.TLabel');self.input_hint.grid(row=1,column=0,sticky='w',pady=(0,self.dp(8)))
        self.canvas=tk.Canvas(p,bg='#e7ecf2',highlightthickness=0,width=1,height=1);self.canvas.grid(row=2,column=0,sticky='nsew');self.canvas.bind('<Configure>',self.resized);self.canvas.bind('<Button-1>',self.clicked)
        row=ttk.Frame(p);row.grid(row=3,column=0,sticky='ew',pady=(self.dp(10),0));row.columnconfigure(0,weight=1)
        self.sample_count=ttk.Label(row,text=self.t('支持 24 色卡'),style='Muted.TLabel');self.sample_count.grid(row=0,column=0,sticky='w')
        adjust=ttk.Menubutton(row,text=self.t('调整色卡'));adjust.grid(row=0,column=1,padx=self.dp(8));m=tk.Menu(adjust,tearoff=False);adjust['menu']=m
        for label,command in [(self.t('左眼重选四点'),lambda:self.begin_pick(0)),(self.t('右眼重选四点'),lambda:self.begin_pick(1)),(self.t('重新自动识别'),self.redetect),(self.t('编辑坐标…'),self.edit_coordinates)]:m.add_command(label=label,command=command)
        self.controls.append((adjust,'normal'));self.button(row,self.t('移除此张'),self.remove).grid(row=0,column=2)
    def _preview_page(self):
        p=self.pages[1];p.columnconfigure(0,weight=1);p.rowconfigure(2,weight=1)
        row=ttk.Frame(p);row.grid(row=0,column=0,sticky='ew');row.columnconfigure(0,weight=1)
        self.preview_list=self.combo(row,width=16);self.preview_list.grid(row=0,column=0,sticky='ew');self.preview_list.bind('<<ComboboxSelected>>',lambda e:self.draw_preview())
        self.config_button=self.button(row,self.t('固件 1.22 · 设置'),lambda:self.show_stage(2));self.config_button.grid(row=0,column=1,padx=self.dp(8));self.button(row,self.t('验证详情'),self.details_dialog).grid(row=0,column=2)
        self.legend=ttk.Label(p,text=self.t('每格左半：左眼  /  右半：右眼     上排：校正前  /  下排：校正后（预测）'),style='Muted.TLabel');self.legend.grid(row=1,column=0,sticky='w',pady=self.dp(10))
        frame=ttk.Frame(p);frame.grid(row=2,column=0,sticky='nsew');frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        self.preview_canvas=tk.Canvas(frame,bg=BG,highlightthickness=0,width=1,height=1);self.preview_canvas.grid(row=0,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(frame,command=self.preview_canvas.yview);scroll.grid(row=0,column=1,sticky='ns');self.preview_canvas.configure(yscrollcommand=scroll.set)
        self.preview_canvas.bind('<Configure>',self.resized);self.preview_canvas.bind('<MouseWheel>',lambda e:self.preview_canvas.yview_scroll(-int(e.delta/120),'units'))
        row=ttk.Frame(p);row.grid(row=3,column=0,sticky='ew',pady=(self.dp(8),0));row.columnconfigure(0,weight=1)
        self.metrics=ttk.Label(row,text='',style='Muted.TLabel');self.metrics.grid(row=0,column=0,sticky='w')
        self.button(row,self.t('完整照片'),self.open_preview).grid(row=0,column=1)
    def _output_page(self):
        p=self.pages[2];p.columnconfigure(0,weight=1)
        ttk.Label(p,text=self.t('生成纯颜色固件'),style='Heading.TLabel').grid(row=0,column=0,sticky='w',pady=(self.dp(12),self.dp(8)))
        ttk.Label(p,text=self.t('官方底包已内置。生成后按相机升级流程使用。'),style='Muted.TLabel').grid(row=1,column=0,sticky='w',pady=(0,self.dp(24)))
        ttk.Label(p,text=self.t('保存位置')).grid(row=2,column=0,sticky='w')
        row=ttk.Frame(p);row.grid(row=3,column=0,sticky='ew',pady=(self.dp(8),self.dp(20)));row.columnconfigure(0,weight=1)
        entry=ttk.Entry(row,textvariable=self.destination);entry.grid(row=0,column=0,sticky='ew');entry.bind('<KeyRelease>',lambda e:self.settings_changed());self.controls.append((entry,'normal'));self.button(row,self.t('更改'),self.choose_folder).grid(row=0,column=1,padx=(self.dp(10),0))
        row=ttk.Frame(p);row.grid(row=4,column=0,sticky='w')
        ttk.Label(row,text=self.t('固件版本')).grid(row=0,column=0,padx=(0,self.dp(14)))
        versions=['1.'+str(i)for i in range(22,40)];v=self.combo(row,self.version,width=8,values=versions);v.grid(row=0,column=1);v.bind('<<ComboboxSelected>>',lambda e:self.settings_changed())
        ttk.Label(row,text=self.t('选择与相机当前版本不同的编号'),style='Muted.TLabel').grid(row=0,column=2,padx=self.dp(14))
        ttk.Label(p,text=self.t('仅普通 3D 单拍校色，不添加 RAW 或其他功能。'),style='Muted.TLabel').grid(row=5,column=0,sticky='w',pady=self.dp(22))
        self.export_label=ttk.Label(p,text='',style='Heading.TLabel',justify='left');self.export_label.grid(row=6,column=0,sticky='w',pady=self.dp(10))
    def settings_changed(self):
        self.last_output=None;self.config_button.configure(text=self.t('固件 {0} · 设置', self.version.get()));self.sync()
    def choose_folder(self):
        path=filedialog.askdirectory()
        if path:self.destination.set(path);self.settings_changed()
    def resized(self,event=None):
        if self._draw_job:self.after_cancel(self._draw_job)
        self._draw_job=self.after(80,self.redraw)
    def redraw(self):
        self._draw_job=None
        if self._forced_scale is None:
            scale=window_dpi(self)/96
            if abs(scale-self.scale)>.02:self.scale=scale;self._style()
        available=max(self.dp(200),self.winfo_width()-self.primary.winfo_reqwidth()-self.dp(90))
        self.status_label.configure(wraplength=available);self.input_hint.configure(wraplength=max(100,self.body.winfo_width()-self.dp(40)))
        self.export_label.configure(wraplength=max(100,self.body.winfo_width()-self.dp(40)))
        self.legend.configure(wraplength=max(100,self.body.winfo_width()-self.dp(40)))
        self.metrics.configure(wraplength=max(100,self.body.winfo_width()-self.dp(180)))
        if self.stage==0:self.draw()
        elif self.stage==1:self.draw_preview()
    def show_stage(self,n):
        self.stage=n;self.pages[n].tkraise()
        for i,b in enumerate(self.nav):b.configure(style='Selected.TButton' if i==n else 'TButton')
        self.sync();self.resized()
    def current(self):return self.shots[self.list.current()] if self.shots and self.list.current()>=0 else None
    def ready(self):
        return bool(self.shots) and all(c is not None and len(c)==4 for s in self.shots for c in s['corners'])
    def sync(self):
        if not hasattr(self,'primary'):return
        for w,state in self.controls:w.configure(state='disabled' if self.busy else state)
        if self.busy:self.primary.configure(text=self.t('处理中…'),state='disabled');return
        if self.stage==0:
            self.primary.configure(text=self.t('分析并预览') if self.shots else self.t('添加照片'),state='normal' if not self.shots or self.ready()else 'disabled')
        elif self.last_output:self.primary.configure(text=self.t('打开输出文件夹'),state='normal')
        else:self.primary.configure(text=self.t('生成固件'),state='normal' if self.result and self.result['report']['passed']else 'disabled')
    def primary_action(self):
        if self.stage==0:self.analyze() if self.shots else self.add()
        elif self.last_output:os.startfile(self.last_output)
        else:self.generate()
    def invalidate(self):
        self.result=None;self.last_output=None;self.export_label.configure(text='');self.metrics.configure(text='');self.preview_list.set('');self.preview_list.configure(values=[]);self.preview_canvas.delete('all');self.sync()
    def task(self,fn,done):
        if self.busy:return
        self.busy=True;self.sync();self.progress.grid();self.progress.start(12)
        def worker():
            try:self.events.put(('done',done,fn()))
            except Exception as e:self.events.put(('error',e,traceback.format_exc()))
        threading.Thread(target=worker,daemon=True).start()
    def notify(self,text):
        key=getattr(text,'key',str(text))
        if key=='读取照片':short=msg('正在读取照片与定位色卡…')
        elif key=='选择矩阵与平滑残差参数（逐色块留出验证）':short=msg('正在分析左右眼颜色…')
        elif key=='精确整数插值与等质量 JPEG 验证：{0}':short=msg('正在检查校正效果…')
        else:short=self.t('正在验证固件…')
        self.events.put(('status',short))
    def drain(self):
        try:
            while True:
                item=self.events.get_nowait()
                if item[0]=='status':self.status.set(item[1]);continue
                self.busy=False;self.progress.stop();self.progress.grid_remove()
                if item[0]=='done':
                    try:item[1](item[2])
                    except Exception as e:self.status.set(self.t('未完成'));messagebox.showerror(self.t('无法继续'),translate(e,self.language));self.last_error=traceback.format_exc()
                else:self.status.set(self.t('未完成，请查看提示。'));messagebox.showerror(self.t('无法继续'),translate(item[1],self.language));self.last_error=item[2]
                self.sync()
        except queue.Empty:pass
        self._drain_job=self.after(100,self.drain)
    def add(self):
        paths=filedialog.askopenfilenames(filetypes=[(self.t('双眼 MPO'),'*.MPO')])
        if not paths:return
        self.invalidate();seen={s['sha256']for s in self.shots}
        def run():
            out=[]
            for path in paths:
                self.notify(self.t('读取照片'));s=read_mpo(path)
                if s['sha256']in seen:continue
                seen.add(s['sha256']);s['corners']=[auto_corners(x)for x in s['images']];out.append(s)
            return out
        self.task(run,self.added)
    def added(self,shots):
        self.shots.extend(shots);self.list.configure(values=[s['name']for s in self.shots])
        if self.shots:self.list.current(len(self.shots)-1)
        self.select();self.show_stage(0)
    def select(self,event=None):
        self.pick=None;s=self.current();self.sample_count.configure(text=self.t('{0} 张样片', len(self.shots)))
        if s:
            found=all(c is not None and len(c)==4 for c in s['corners'])
            self.input_hint.configure(text=self.t('请看一眼采样框；位置正确即可分析。') if found else self.t('未识别到完整色卡，请用“调整色卡”重选四点。'))
            self.status.set(self.t('准备分析全部样片。') if self.ready()else self.t('请完成色卡定位。'))
        else:self.input_hint.configure(text=self.t('导入后自动识别色卡。'));self.status.set(self.t('添加同一台相机的 MPO 色卡照片。'))
        self.draw();self.sync()
    def remove(self):
        if self.current():del self.shots[self.list.current()];self.invalidate()
        self.list.configure(values=[s['name']for s in self.shots]);self.list.set('')
        if self.shots:self.list.current(0)
        self.select()
    def draw(self):
        self.canvas.delete('all');self.photo_refs=[];self.viewmaps=[];s=self.current();cw,ch=self.canvas.winfo_width(),self.canvas.winfo_height()
        if cw<4 or ch<4:return
        if not s:
            self.canvas.create_text(cw/2,ch/2,text=self.t('添加 MPO 色卡照片'),fill=MUTED,font=('Microsoft YaHei UI',18));return
        for eye,rgb in enumerate(s['images']):
            scale=max(.001,min((cw/2-self.dp(22))/rgb.shape[1],(ch-self.dp(44))/rgb.shape[0]));w,h=max(1,round(rgb.shape[1]*scale)),max(1,round(rgb.shape[0]*scale))
            x=eye*cw/2+(cw/2-w)/2;y=self.dp(32)+(ch-self.dp(32)-h)/2
            photo=ImageTk.PhotoImage(Image.fromarray(rgb).resize((w,h),Image.Resampling.LANCZOS));self.photo_refs.append(photo);self.canvas.create_image(x,y,image=photo,anchor='nw');self.viewmaps.append((x,y,scale))
            self.canvas.create_text(eye*cw/2+self.dp(14),self.dp(16),text=self.t('左眼 · 基准') if eye==0 else self.t('右眼'),anchor='w',fill=INK,font=('Microsoft YaHei UI',11,'bold'))
            c=s['corners'][eye]
            if c is not None and len(c)==4:
                try:
                    t=homography(c)
                    for i in range(24):
                        u,v=i%6,i//6;q=project(t,[(u-.24,v-.24),(u+.24,v-.24),(u+.24,v+.24),(u-.24,v+.24)])*scale+[x,y]
                        self.canvas.create_polygon(q.ravel().tolist(),outline='white',width=self.dp(1),fill='')
                except ValueError:pass
            if c:
                for i,point in enumerate(c):
                    px,py=np.array(point)*scale+[x,y];r=self.dp(4);self.canvas.create_oval(px-r,py-r,px+r,py+r,fill='#245bd6',outline='white',width=self.dp(1))
                    self.canvas.create_text(px+self.dp(8),py-self.dp(6),text=str([1,6,19,24][i]),anchor='w',fill='white',font=('Microsoft YaHei UI',10,'bold'))
    def begin_pick(self,eye):
        if not self.current():return
        self.invalidate();self.show_stage(0);self.current()['corners'][eye]=[];self.pick=eye;self.draw();self.sync();self.status.set(self.t('点击深肤色色块中心（1）。'))
    def clicked(self,event):
        if self.busy or self.pick is None:return
        eye=self.pick;s=self.current();x,y,scale=self.viewmaps[eye];point=[(event.x-x)/scale,(event.y-y)/scale];h,w=s['images'][eye].shape[:2]
        if not 0<=point[0]<w or not 0<=point[1]<h:return
        s['corners'][eye].append(point);n=len(s['corners'][eye])
        if n==4:self.pick=None;self.status.set(self.t('定位完成，可以分析。'))
        else:self.status.set(self.t('下一点：{0}的中心。', [self.t('深肤色（1）'), self.t('青绿（6）'), self.t('白色（19）'), self.t('黑色（24）')][n]))
        self.draw();self.sync()
    def edit_coordinates(self):
        s=self.current()
        if not s:return
        win=tk.Toplevel(self);win.title(self.t('采样坐标'));win.transient(self);win.grab_set();entries=[]
        for eye in range(2):
            ttk.Label(win,text=self.t('左眼')if eye==0 else self.t('右眼')).grid(row=0,column=eye*3,padx=self.dp(16),pady=self.dp(10));values=s['corners'][eye]or [];entries.append([])
            for i in range(4):
                ttk.Label(win,text=str([1,6,19,24][i])).grid(row=i+1,column=eye*3);pair=[]
                for j in range(2):
                    v=tk.StringVar(value=f'{values[i][j]:.2f}'if len(values)==4 else '0');ttk.Entry(win,textvariable=v,width=10).grid(row=i+1,column=eye*3+j+1,padx=self.dp(4),pady=self.dp(4));pair.append(v)
                entries[eye].append(pair)
        def save():
            try:
                c=[[[float(v.get())for v in pair]for pair in eye]for eye in entries]
                for points in c:homography(points)
                s['corners']=c;self.invalidate();self.select();win.destroy()
            except ValueError as e:messagebox.showerror(self.t('坐标有误'),translate(e,self.language),parent=win)
        ttk.Button(win,text=self.t('保存'),command=save).grid(row=5,column=0,columnspan=6,pady=self.dp(12))
    def redetect(self):
        s=self.current()
        if s:self.invalidate();self.task(lambda:[auto_corners(x)for x in s['images']],lambda c:self.detected(s,c))
    def detected(self,s,c):s['corners']=c;self.select()
    def analyze(self):
        if not self.ready():messagebox.showinfo(self.t('色卡定位'),self.t('请先完成左右眼的色卡定位。'));return
        kelvin=project_kelvin(self.kelvin.get());self.invalidate();self.status.set(self.t('正在分析颜色…'))
        self.task(lambda:calibrate(self.shots,kelvin,self.notify),self.analyzed)
    def analyzed(self,result):
        self.result=result;self.preview_list.configure(values=[s['name']for s in self.shots]);self.preview_list.current(0);self.show_stage(1)
        self.status.set(self.t('校正预测已完成。')if result['report']['passed']else self.t('验证未通过，请查看详情。'))
    def draw_preview(self):
        self.preview_canvas.delete('all')
        if not self.result:
            self.preview_canvas.create_text(self.preview_canvas.winfo_width()/2,self.preview_canvas.winfo_height()/2,text=self.t('分析后显示颜色对比'),fill=MUTED,font=('Microsoft YaHei UI',16));return
        i=max(0,self.preview_list.current());draw_canvas(self.preview_canvas,self.result['comparisons'][i],self.scale,self.language)
        v=next(x for x in self.result['report']['validation']if x['file']==self.shots[i]['name']and x['radius']==.24)
        def change(key):
            before,after=v['before'][key],v['after'][key]
            if before<1e-8:return self.t('已接近一致')if after<.001 else f'{after:.3f}'
            pct=100*(1-after/before);return (self.t('减少 ')if pct>=0 else self.t('增加 '))+f'{abs(pct):.0f}%'
        self.metrics.configure(text=self.t('色差 {0}    亮度差 {1}    {2}/24 色块参与拟合', change('chroma_rmse'), change('brightness_ev_rmse'), len(v['valid_patches'])))
    def details_dialog(self):
        if not self.result:return
        r=self.result['report'];lines=[self.t('离线验证：{0}', self.t('通过') if r['passed'] else self.t('未通过')),self.t('色差为归一化线性 RGB 距离；不是绝对色准认证。'),self.t('灰阶、亮度、未拟合外环和留出颜色均已检查。'),self.t('* 表示未参与拟合的色块。'),'']+translate(r['blocked']+r['warnings'],self.language)
        for v in r['validation']:
            if v['radius']==.24:lines.append(self.t('{0}：色差 {1:.4f} → {2:.4f}，亮度 {3:.3f} → {4:.3f} EV', v['file'], v['before']['chroma_rmse'], v['after']['chroma_rmse'], v['before']['brightness_ev_rmse'], v['after']['brightness_ev_rmse']))
        self.text_dialog(self.t('验证详情'),'\n'.join(lines))
    def text_dialog(self,title,text):
        win=tk.Toplevel(self);win.title(title);win.geometry(f'{self.dp(660)}x{self.dp(420)}');win.transient(self)
        box=tk.Text(win,wrap='word',font=('Microsoft YaHei UI',11),bg='white',fg=INK,padx=self.dp(18),pady=self.dp(16));box.pack(fill='both',expand=True);box.insert('1.0',text);box.configure(state='disabled')
    def photo_info(self):
        s=self.current()
        if s:self.text_dialog(self.t('样片信息'),s['name']+'\n\n'+json.dumps(s['metadata'],ensure_ascii=False,indent=2))
    def help(self):self.text_dialog(self.t('使用帮助'),self.t('添加同一台相机、官方原版固件拍摄的 MPO 色卡样片。默认按官方样片处理。\n\n1. 看一眼自动采样框；不正确时调整四点：深肤色、青绿、白、黑的中心。\n2. 点击“分析并预览”。色块左半为左眼、右半为右眼，上排校正前、下排校正后。\n3. 点击“生成固件”。官方底包已内置，版本和保存位置可在第 3 步修改。\n\n默认只对齐双眼。选填光源时，同时通过灰阶测量共同白平衡。\n\n生成固定校正的普通 3D 单拍固件，不含 RAW。离线预测不等于所有光源或实机行为均已验证。'))
    def open_preview(self):
        if not self.result:return
        win=tk.Toplevel(self);win.title(self.t('完整照片 · 离线预测'));win.geometry(f'{self.dp(1000)}x{self.dp(600)}')
        c=tk.Canvas(win);sx=ttk.Scrollbar(win,orient='horizontal',command=c.xview);sy=ttk.Scrollbar(win,command=c.yview);sx.pack(side='bottom',fill='x');sy.pack(side='right',fill='y');c.pack(fill='both',expand=True)
        im=preview_image(self.result['previews'][max(0,self.preview_list.current())],self.dp(700),self.language);win.ref=ImageTk.PhotoImage(im);c.create_image(0,0,anchor='nw',image=win.ref);c.configure(scrollregion=(0,0,im.width,im.height),xscrollcommand=sx.set,yscrollcommand=sy.set)
    def generate(self):
        if not self.result or not self.result['report']['passed']:return
        result=self.result;dest=self.destination.get();version=self.version.get();label=Path(self.shots[0]['name']).stem
        self.show_stage(2);self.status.set(self.t('正在生成并验证固件…'))
        self.task(lambda:export(result,None,dest,label,version,progress=self.notify,language=self.language),self.exported)
    def exported(self,path):
        self.last_output=str(path);self.export_label.configure(text=self.t('已生成\n{0}', str(path)));self.status.set(self.t('固件与颜色对比图已保存。'));self.sync()
    def save_project(self):
        if not self.shots:return
        path=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[(self.t('校准项目'),'*.json')])
        if path:
            doc=dict(schema='w3cal-project-3',kelvin=project_kelvin(self.kelvin.get()),samples=[{k:s[k]for k in ('path','sha256','corners')}for s in self.shots])
            Path(path).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');self.status.set(self.t('项目已保存。'))
    def open_project(self):
        path=filedialog.askopenfilename(filetypes=[(self.t('校准项目'),'*.json')])
        if not path:return
        try:
            doc=json.loads(Path(path).read_text(encoding='utf-8'))
            if doc.get('schema')not in ('w3cal-project-1','w3cal-project-2','w3cal-project-3'):raise ValueError(self.t('项目格式不支持'))
            value=project_kelvin(doc.get('kelvin'));lamp=self.t(LIGHTS[0]) if value is None else f'{value} K'
            if value is not None and lamp not in LIGHTS or not isinstance(doc.get('samples'),list):raise ValueError(self.t('项目设置无效'))
        except Exception as e:messagebox.showerror(self.t('无法打开'),translate(e,self.language));return
        def run():
            shots=[]
            for saved in doc['samples']:
                s=read_mpo(saved['path'])
                if s['sha256']!=saved['sha256']:raise ValueError(self.t('样片已改变：{0}', saved['path']))
                s['corners']=saved['corners'];shots.append(s)
            return shots
        def done(shots):self.invalidate();self.shots=[];self.kelvin.set(lamp);self.added(shots)
        self.task(run,done)
    def close(self):
        if self.busy:messagebox.showinfo(self.t('正在处理'),self.t('请等待当前步骤完成。'));return
        self.destroy()
    def destroy(self):
        for job in (self._draw_job,self._drain_job):
            if job:
                try:self.after_cancel(job)
                except tk.TclError:pass
        super().destroy()

def main(language=None):App(language=language).mainloop()
