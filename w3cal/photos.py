"""MPO originals, independent chart geometry, and measured patch statistics."""
from .i18n import msg,translate
from pathlib import Path
from io import BytesIO
import hashlib
import numpy as np
import cv2
from PIL import Image,JpegImagePlugin,ExifTags

NAMES=[msg('深肤色'),msg('浅肤色'),msg('天空蓝'),msg('叶绿'),msg('紫蓝'),msg('青绿'),msg('橙'),msg('深紫蓝'),msg('中红'),msg('紫'),msg('黄绿'),msg('橙黄'),msg('蓝'),msg('绿'),msg('红'),msg('黄'),msg('洋红'),msg('青'),msg('白'),msg('亮灰'),msg('中亮灰'),msg('中灰'),msg('深灰'),msg('黑')]
LUMA=np.array([.2126,.7152,.0722])
RGB_YC=np.array([[.299,-.168736,.5],[.587,-.331264,-.418688],[.114,.5,-.081312]])
YC_RGB=np.linalg.inv(RGB_YC)
def linear(rgb):
    x=np.asarray(rgb,float)/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
def encoded(x):
    x=np.maximum(x,0)
    return 255*np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)
def read_mpo(path):
    data=Path(path).read_bytes()
    with Image.open(BytesIO(data)) as m:
        if m.format!='MPO' or m.n_frames!=2:raise ValueError(msg('需要含两张照片的原始 W3 MPO 文件。'))
        offsets=m._MpoImageFile__mpoffsets
        entries=m.mpinfo[0xb002]
        images=[];packed=[];meta=[];jpeg=[]
        for i in range(2):
            raw=data[offsets[i]:offsets[i]+entries[i]['Size']]
            with JpegImagePlugin.JpegImageFile(BytesIO(raw)) as im:
                if im.width%2 or im.width*im.height>12000000:raise ValueError(msg('照片尺寸不支持。'))
                ex=im.getexif();exif={**dict(ex),**ex.get_ifd(0x8769)}
                if str(exif.get(272,'')).strip()!='FinePix REAL 3D W3':raise ValueError(msg('仅支持 FinePix REAL 3D W3 原始照片。'))
                meta.append({ExifTags.TAGS.get(k,str(k)):str(v) for k,v in exif.items() if k in (271,272,305,306,33434,33437,34855,37385,37386,41987,36867)})
                images.append(np.asarray(im.convert('RGB')).copy())
                jpeg.append(dict(qtables=im.quantization,subsampling=JpegImagePlugin.get_sampling(im)))
            with JpegImagePlugin.JpegImageFile(BytesIO(raw)) as im:
                im.draft('YCbCr',im.size);yc=np.asarray(im)
                if im.mode!='YCbCr':raise ValueError(msg('JPEG 色彩空间不支持。'))
                p=np.empty((im.height,im.width//2,4),'uint8')
                p[:,:,0]=yc[:,::2,0];p[:,:,1]=yc[:,1::2,0]
                p[:,:,2:]=(yc[:,::2,1:].astype('uint16')+yc[:,1::2,1:]+1)//2
                packed.append(p)
    if images[0].shape!=images[1].shape:raise ValueError(msg('左右图像尺寸不一致。'))
    return dict(path=str(Path(path).resolve()),name=Path(path).name,sha256=hashlib.sha256(data).hexdigest(),
        images=images,packed=packed,jpeg=jpeg,metadata=meta)

def homography(corners):
    # Coordinates are centres of 1,6,19,24, not the outer black border.
    q=np.asarray(corners,np.float32)
    if q.shape!=(4,2) or not np.isfinite(q).all():raise ValueError(msg('四个色块中心坐标无效。'))
    poly=q[[0,1,3,2]]
    if not cv2.isContourConvex(poly) or abs(cv2.contourArea(poly))<100:raise ValueError(msg('色卡四点交叉或面积太小。'))
    return cv2.getPerspectiveTransform(np.float32([[0,0],[5,0],[0,3],[5,3]]),q)
def project(h,points):
    p=np.c_[np.asarray(points).reshape(-1,2),np.ones(np.asarray(points).reshape(-1,2).shape[0])]@h.T
    return p[:,:2]/p[:,2:]
def sample(image,corners,radius=.24,ring=False):
    h=homography(corners); rows=[]
    for i in range(24):
        x,y=i%6,i//6
        quad=project(h,[(x-radius,y-radius),(x+radius,y-radius),(x+radius,y+radius),(x-radius,y+radius)])
        if (quad<0).any() or (quad[:,0]>=image.shape[1]).any() or (quad[:,1]>=image.shape[0]).any():raise ValueError(msg('色块超出照片，请调整四点。'))
        lo=np.floor(quad.min(0)).astype(int);hi=np.ceil(quad.max(0)).astype(int)+1
        mask=np.zeros((hi[1]-lo[1],hi[0]-lo[0]),'uint8');cv2.fillConvexPoly(mask,np.rint(quad-lo).astype('int32'),1)
        if ring:
            inner=project(h,[(x-.24,y-.24),(x+.24,y-.24),(x+.24,y+.24),(x-.24,y+.24)])
            cv2.fillConvexPoly(mask,np.rint(inner-lo).astype('int32'),0)
        pixels=image[lo[1]:hi[1],lo[0]:hi[0]][mask.astype(bool)]
        if len(pixels)<64:raise ValueError(msg('色卡太小，每个采样色块至少需要 64 像素。'))
        rows.append(dict(name=NAMES[i],linear=linear(pixels).mean(0).tolist(),
            median=np.median(pixels,axis=0).tolist(),clipped=float(np.mean(np.any((pixels<=2)|(pixels>=250),1))),
            spread=float(np.median(np.std(pixels,axis=0))),pixels=len(pixels)))
    return rows

def auto_corners(rgb):
    # Find the black card perimeter, then fit its 24 flat interiors. No chart
    # reference RGB values enter the colour calibration itself.
    scale=min(1,1000/rgb.shape[1]);small=cv2.resize(rgb,None,fx=scale,fy=scale)
    gray=cv2.cvtColor(small,cv2.COLOR_RGB2GRAY);h,w=gray.shape
    candidates=[]
    for level in (35,55,75,95,115):
        mask=(gray<level).astype('uint8')*255
        contours,_=cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area=abs(cv2.contourArea(c))
            if not .04*w*h<area<.85*w*h:continue
            q=cv2.approxPolyDP(c,.025*cv2.arcLength(c,True),True).reshape(-1,2)
            if len(q)!=4 or not cv2.isContourConvex(q):continue
            q=q.astype('float32');q=q[np.argsort(np.arctan2(q[:,1]-q[:,1].mean(),q[:,0]-q[:,0].mean()))]
            for rot in range(4):
                outer=np.roll(q,rot,axis=0)
                t=cv2.getPerspectiveTransform(np.float32([[0,0],[1,0],[1,1],[0,1]]),outer)
                # Chart margins vary by manufacturer; search centre-grid insets.
                for top in (.12,.16,.20):
                    centers=project(t,[(.105,top),(.895,top),(.105,.85),(.895,.85)])
                    try:
                        obs=sample(small,centers,radius=.18)
                        m=np.array([z['median'] for z in obs]);v=np.array([z['spread'] for z in obs])
                        lum=m@LUMA;sat=m.max(1)-m.min(1)
                        # Six neutral patches descending and chromatic top rows.
                        if np.sum(np.diff(lum[18:])< -5)<4 or lum[18]<80 or np.median(sat[:18])<25:continue
                        score=float(lum[18]-lum[23]-2*np.mean(sat[18:])-4*np.mean(v)+np.median(sat[:18]))
                        candidates.append((score,centers/scale))
                    except ValueError:pass
    if not candidates:return None
    best=max(candidates,key=lambda z:z[0])[1]
    # Detect each patch's flat interior around the provisional centres; robust
    # projective refinement prevents border / printed label contamination.
    t=homography(best*scale);grid=project(t,[(i%6,i//6) for i in range(24)])
    detected=[];ideal=[]
    edges=cv2.Canny(gray,35,100);cs,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for c in cs:
        a=abs(cv2.contourArea(c));q=cv2.approxPolyDP(c,.035*cv2.arcLength(c,True),True)
        if len(q)==4 and cv2.isContourConvex(q) and 100<a<w*h*.035:
            boxes.append(q.reshape(4,2).mean(0))
    spacing=np.linalg.norm(grid[1]-grid[0])
    for i,g in enumerate(grid):
        if boxes:
            distances=np.linalg.norm(np.array(boxes)-g,axis=1);j=np.argmin(distances)
            if distances[j]<spacing*.28:detected.append(boxes[j]);ideal.append([i%6,i//6])
    if len(ideal)>=10:
        t,_=cv2.findHomography(np.float32(ideal),np.float32(detected),cv2.RANSAC,spacing*.1)
        if t is not None:best=project(t,[(0,0),(5,0),(0,3),(5,3)])/scale
    return best.tolist()

def recompress(p,jpeg):
    h,n,_=p.shape;yc=np.empty((h,n*2,3),'uint8')
    for i in (0,1):yc[:,i::2,0]=p[:,:,i];yc[:,i::2,1:]=p[:,:,2:]
    out=BytesIO();Image.frombytes('YCbCr',(n*2,h),yc.tobytes()).save(out,'JPEG',**jpeg)
    with Image.open(out) as im:return np.asarray(im.convert('RGB')).copy()
