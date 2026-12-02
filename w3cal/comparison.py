"""Honest split swatches: the same measured patch, with no display enhancement."""
from .i18n import msg,translate
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from .photos import sample,encoded,NAMES

def measured_comparison(images,corners,valid=None):
    # [original left, target left, original right proxy, predicted right].
    colours=[]
    for image,eye in zip(images,(0,0,1,1)):
        means=np.array([p['linear'] for p in sample(image,corners[eye])])
        colours.append(encoded(means).round().clip(0,255).astype('uint8'))
    valid=set(range(1,25) if valid is None else valid)
    return [dict(index=i+1,name=NAMES[i],accepted=i+1 in valid,
        before=[colours[0][i].tolist(),colours[2][i].tolist()],
        after=[colours[1][i].tolist(),colours[3][i].tolist()]) for i in range(24)]

def hex_colour(rgb):return '#'+''.join(f'{int(x):02x}' for x in rgb)

def tile_layout(width,height,scale=1,min_six_width=660):
    # Both rows always share the same width and an exact central L/R seam.
    columns=6 if width>=min_six_width*scale else 4
    rows=(24+columns-1)//columns
    margin=12*scale;gap=10*scale
    cell_w=(width-2*margin-gap*(columns-1))/columns
    cell_h=max(76*scale,(height-2*margin-gap*(rows-1))/rows)
    return [dict(x=margin+(i%columns)*(cell_w+gap),y=margin+(i//columns)*(cell_h+gap),
        width=cell_w,height=cell_h)for i in range(24)],rows*cell_h+(rows-1)*gap+2*margin

def draw_canvas(canvas,patches,scale=1,language='zh'):
    canvas.delete('all');width=max(80,canvas.winfo_width());height=max(80,canvas.winfo_height())
    layout,total=tile_layout(width,height,scale,900 if language=='en' else 660);canvas.configure(scrollregion=(0,0,width,total))
    for patch,box in zip(patches,layout):
        x,y,w,h=[box[k] for k in ('x','y','width','height')]
        text=f"{patch['index']:02d} {translate(patch['name'],language)}"+(' *' if not patch['accepted'] else '')
        label=canvas.create_text(x,y,anchor='nw',text=text,font=('Microsoft YaHei UI',10),fill='#243247',width=w,tags=(f'patch-label-{patch["index"]}',))
        label_space=max(28*scale,canvas.bbox(label)[3]-y+4*scale);swatch_h=(h-label_space-5*scale)/2
        for row,key in enumerate(('before','after')):
            top=y+label_space+row*(swatch_h+5*scale)
            for eye,rgb in enumerate(patch[key]):
                canvas.create_rectangle(x+eye*w/2,top,x+(eye+1)*w/2,top+swatch_h,fill=hex_colour(rgb),outline='',tags=(f'patch-{patch["index"]}-{key}-{eye}',))
            canvas.create_rectangle(x,top,x+w,top+swatch_h,outline='#d1d8e2',width=1)
    return layout,total

def comparison_image(patches,width=1800,language='zh'):
    t=lambda key,*values:msg(key,*values,language=language)
    scale=width/1000;header=100*scale;height=header+650*scale
    out=Image.new('RGB',(width,round(height)),'#f5f7fa');d=ImageDraw.Draw(out)
    def font(size):
        try:return ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',round(size*scale))
        except OSError:return ImageFont.load_default(size=round(size*scale))
    d.text((20*scale,12*scale),t('左右眼颜色对比 · 离线预测'),font=font(21),fill='#17263b')
    d.text((20*scale,50*scale),t('每格左半＝左眼，右半＝右眼。上排：校正前；下排：校正后。'),font=font(14),fill='#45566c')
    d.text((20*scale,74*scale),t('* 未参与拟合的色块'),font=font(11),fill='#526278')
    layout,_=tile_layout(width,height-header,scale)
    for patch,b in zip(patches,layout):
        x,y,w,h=b['x'],b['y']+header,b['width'],b['height']
        label=f"{patch['index']:02d} {translate(patch['name'],language)}"+(' *' if not patch['accepted'] else '')
        size=13
        while d.textlength(label,font=font(size))>w and size>9:size-=.5
        d.text((x,y),label,font=font(size),fill='#243247')
        sh=(h-33*scale)/2
        for row,key in enumerate(('before','after')):
            top=y+28*scale+row*(sh+5*scale)
            for eye,rgb in enumerate(patch[key]):
                d.rectangle((round(x+eye*w/2),round(top),round(x+(eye+1)*w/2)-1,round(top+sh)-1),fill=tuple(rgb))
    return out
