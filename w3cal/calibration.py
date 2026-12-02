"""Measured linear-RGB CCM + regularized smooth residual, with exact Q3 replay."""
from .i18n import msg,translate
import hashlib
import numpy as np
from .photos import linear,encoded,RGB_YC,YC_RGB,LUMA,sample,recompress
BAYER=np.array([0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5],dtype='int32')

def apply(packed,table):
    table=np.asarray(table,'int8');size=table.shape[0];shift=4 if size==16 else 5
    if table.shape!=(size,size,size,3) or size not in (8,16):raise ValueError('Invalid LUT')
    # Preserve full-frame Bayer phase while limiting working memory.
    out=np.empty_like(packed);h,n,_=packed.shape
    for y in range(0,h,32):
        p=packed[y:y+32].astype('int16');a,b,u,v=p.transpose(2,0,1)
        coords=np.stack(((a+b+1)//2,u,v),axis=-1);cells=coords>>shift
        frac=coords% (1<<shift);frac[cells==size-1]=0
        steps=np.broadcast_to(np.array([size*size,size,1]),coords.shape).copy();steps[cells==size-1]=0
        order=np.argsort(-frac,axis=-1,kind='stable');f=np.take_along_axis(frac,order,axis=-1);s=np.take_along_axis(steps,order,axis=-1)
        ids=cells[...,0]*size*size+cells[...,1]*size+cells[...,2]
        weights=np.stack(((1<<shift)-f[...,0],f[...,0]-f[...,1],f[...,1]-f[...,2],f[...,2]),axis=-1)
        offsets=np.concatenate((np.zeros_like(ids)[...,None],np.cumsum(s,axis=-1)),axis=-1)
        raw=np.sum(table.reshape(-1,3)[ids[...,None]+offsets].astype('int32')*weights[...,None],axis=-2)
        raw[(a+b==0)|(a+b==510)]=0
        phase=(((h-np.arange(y,y+len(p)))&3)[:,None]*4+((n-np.arange(n))&3)[None,:])
        dy,du,dv=((raw+(BAYER[phase][...,None]<<(shift-1)))>>(shift+3)).transpose(2,0,1)
        out[y:y+len(p)]=np.stack((a+dy,b+dy,u+du,v+dv),axis=-1).clip(0,255).astype('uint8')
    return out

def metric(pred,ref):
    a,b=[x/np.maximum(x.sum(1),1e-8)[:,None] for x in (pred,ref)]
    c=np.linalg.norm(a-b,axis=1);ev=np.log2(np.maximum(pred@LUMA,1e-8)/np.maximum(ref@LUMA,1e-8))
    return dict(chroma_rmse=float(np.sqrt(np.mean(c*c))),brightness_ev_rmse=float(np.sqrt(np.mean(ev*ev))),
        chroma=c.tolist(),ev=ev.tolist())

def fit(right,left,sigma=45.,ridge=.1):
    w=1/np.maximum(left.sum(1),.025)
    matrix=np.linalg.solve(right.T@(w[:,None]*right)+np.eye(3),right.T@(w[:,None]*left)+np.eye(3))
    nodes=encoded(right)@RGB_YC+[0,128,128]
    delta=(encoded(left)-encoded(np.clip(right@matrix,0,1)))@RGB_YC
    k=np.exp(-np.sum((nodes[:,None]-nodes[None,:])**2,axis=-1)/(2*sigma*sigma))
    coef=np.linalg.solve(k+ridge*np.eye(len(nodes)),delta)
    return dict(matrix=matrix.tolist(),nodes=nodes.tolist(),coefficients=coef.tolist(),sigma=sigma,ridge=ridge)

def transform(yc,model):
    rgb=np.clip((yc-[0,128,128])@YC_RGB,0,255)
    base=encoded(np.clip(linear(rgb)@np.array(model['matrix']),0,1))
    k=np.exp(-np.sum((yc[...,None,:]-np.array(model['nodes']))**2,axis=-1)/(2*model['sigma']**2))
    delta=(base-rgb)@RGB_YC+k@np.array(model['coefficients'])
    return bounded(yc,delta)
def bounded(yc,delta):
    peak=np.max(np.abs(delta),axis=-1);delta=delta*np.minimum(1,15/np.maximum(peak,1e-12))[...,None]
    lo=np.clip(yc[...,0]/28,0,1);lo=lo*lo*(3-2*lo)
    return yc+delta*lo[...,None]
def grid(size):
    return np.stack(np.meshgrid(*([np.arange(size)*(256//size)]*3),indexing='ij'),axis=-1)
def table_for(model):
    yc=grid(16);return np.rint((transform(yc,model)-yc)*8).clip(-120,120).astype('int8')
def wb_table(gain):
    yc=grid(8);rgb=np.clip((yc-[0,128,128])@YC_RGB,0,255)
    delta=(encoded(np.clip(linear(rgb)*gain,0,1))-rgb)@RGB_YC
    return np.rint((bounded(yc,delta)-yc)*8).clip(-120,120).astype('int8')
def means(rows):return np.array([r['linear'] for r in rows])

def calibrate(shots,kelvin=None,progress=lambda s:None):
    if kelvin is not None and not 2000<=kelvin<=12000:raise ValueError(msg('光源色温范围为 2000–12000 K。'))
    if not shots:raise ValueError(msg('请导入同一台相机的色卡 MPO。'))
    observations=[];warnings=[];seen=set()
    for shot in shots:
        if shot['sha256'] in seen:raise ValueError(msg('重复样片不增加校准依据，请移除重复文件。'))
        seen.add(shot['sha256'])
        obs=[sample(im,c) for im,c in zip(shot['images'],shot['corners'])]
        valid=np.array([all(r[i]['clipped']<.01 and min(r[i]['median'])>=20 and r[i]['spread']<18 for r in obs) for i in range(24)])
        if valid[:18].sum()<12 or valid[18:23].sum()<3:raise ValueError(msg('{0}：有效颜色或灰阶不足，请检查四点位置、过曝和曝光。', shot['name']))
        # Geometry/order checks independent of camera colour matching.
        for eye in obs:
            lum=means(eye)@LUMA
            if np.sum(np.diff(lum[18:])<0)<4:raise ValueError(msg('{0}：灰阶顺序不正确，四点必须依次为 1、6、19、24。', shot['name']))
        observations.append((obs,valid))
        if (~valid).any():warnings.append(msg('{0} 排除低信噪/剪切色块：{1}', shot['name'], ','.join((str(i + 1) for i in np.where(~valid)[0]))))
    gain=np.ones(3)
    if kelvin is not None:
        neutral=[]
        for obs,valid in observations:
            v=means(obs[0])[18:23][valid[18:23]]
            neutral.extend((v/(v@LUMA)[:,None]).tolist())
        gain=1/np.median(neutral,axis=0)
        if np.any((gain<.72)|(gain>1.4)):raise ValueError(msg('中性块所需白平衡修正过大；请确认色卡和光源。'))
    lt=wb_table(gain) if kelvin is not None else None
    # Left target is the *quantized firmware result*, not an ideal gain curve.
    targets=[];left_predictions=[];wb_checks=[]
    for shot in shots:
        pred=shot['images'][0] if lt is None else recompress(apply(shot['packed'][0],lt),shot['jpeg'][0])
        left_predictions.append(pred);targets.append(means(sample(pred,shot['corners'][0])))
        if lt is not None:
            before_gray=means(sample(shot['images'][0],shot['corners'][0]))[18:23]
            after_gray=targets[-1][18:23]
            ok=observations[len(targets)-1][1][18:23]
            distance=lambda a:float(np.sqrt(np.mean(np.sum((a[ok]/a[ok].sum(1)[:,None]-1/3)**2,axis=1))))
            old,new=distance(before_gray),distance(after_gray)
            wb_checks.append(dict(file=shot['name'],gray_chroma_before=old,gray_chroma_after=new,passed=new<=old+.001))
    r=np.concatenate([means(obs[1])[v] for obs,v in observations]);l=np.concatenate([t[v] for t,(_,v) in zip(targets,observations)])
    groups=np.concatenate([np.arange(24)[v] for _,v in observations])
    before=metric(r,l);search=[]
    progress(msg('选择矩阵与平滑残差参数（逐色块留出验证）'))
    for sigma in (28.,45.,70.):
        for ridge in (.01,.1,.3):
            predicted=np.empty_like(r)
            for group in np.unique(groups):
                hold=groups==group;model=fit(r[~hold],l[~hold],sigma,ridge)
                yc=encoded(r[hold])@RGB_YC+[0,128,128]
                predicted[hold]=linear(np.clip((transform(yc,model)-[0,128,128])@YC_RGB,0,255))
            m=metric(predicted,l)
            full=fit(r,l,sigma,ridge);yc=encoded(r)@RGB_YC+[0,128,128]
            train=metric(linear(np.clip((transform(yc,full)-[0,128,128])@YC_RGB,0,255)),l)
            norm=lambda z:z['chroma_rmse']/max(before['chroma_rmse'],.003)+z['brightness_ev_rmse']/max(before['brightness_ev_rmse'],.02)
            score=norm(m)+.5*norm(train)
            search.append(dict(sigma=sigma,ridge=ridge,score=score,held_out=m,training=train))
    best=min(search,key=lambda x:x['score']);model=fit(r,l,best['sigma'],best['ridge']);rt=table_for(model)
    checks=[];previews=[];blocked=[msg('{0} 的共同白平衡未改善中性灰', v['file']) for v in wb_checks if not v['passed']]
    for si,shot in enumerate(shots):
        progress(msg('精确整数插值与等质量 JPEG 验证：{0}', shot['name']))
        prior=recompress(shot['packed'][1],shot['jpeg'][1]);after=recompress(apply(shot['packed'][1],rt),shot['jpeg'][1]);target=left_predictions[si]
        valid=observations[si][1]
        for radius,ring in ((.18,False),(.24,False),(.32,True)):
            ref=means(sample(target,shot['corners'][0],radius,ring));a=means(sample(prior,shot['corners'][1],radius,ring));b=means(sample(after,shot['corners'][1],radius,ring))
            m0,m1=metric(a[valid],ref[valid]),metric(b[valid],ref[valid])
            dc=np.array(m1['chroma'])-m0['chroma'];de=np.abs(m1['ev'])-np.abs(m0['ev'])
            passed=(m1['chroma_rmse']<=m0['chroma_rmse']+.0005 and m1['brightness_ev_rmse']<=m0['brightness_ev_rmse']+.006
                and dc.max()<=.006 and de.max()<=.07)
            checks.append(dict(file=shot['name'],radius=radius,unused_ring=ring,valid_patches=(np.where(valid)[0]+1).tolist(),before=m0,after=m1,passed=bool(passed)))
            if not passed:blocked.append(msg('{0} 的色块保护/亮度验证未通过', shot['name']))
        previews.append([shot['images'][0],target,prior,after])
    if best['held_out']['chroma_rmse']>before['chroma_rmse']+.003 or best['held_out']['brightness_ev_rmse']>before['brightness_ev_rmse']+.03:
        blocked.append(msg('留出颜色验证未通过：不能确认校正能推广到未参与拟合的颜色'))
    for table in (rt,lt):
        if table is None:continue
        ramp=np.tile(np.c_[np.arange(256),np.arange(256),np.full(256,128),np.full(256,128)].astype('uint8'),(16,1,1))
        # Check identical phase at every luminance using replicated blocks.
        neutral=np.concatenate([np.tile(ramp[:,:1]*0+np.array([y,y,128,128],dtype='uint8'),(1,16,1)) for y in range(256)],axis=1)
        vals=apply(neutral,table)[:,::16,0]
        if np.min(np.diff(vals.astype(int),axis=1))<0:blocked.append(msg('量化后灰阶不单调'))
    if len(shots)==1:warnings.append(msg('只有一个场景；留出色块和外环验证不等于跨光源实拍验证。'))
    if kelvin is not None:warnings.append(msg('光源 {0} K：由灰阶估算共同白平衡。此固件为固定校正，不会按未来光源自动切换。', str(kelvin)))
    report=dict(schema=1,mode='align_only' if kelvin is None else 'align_and_neutral_wb',kelvin=kelvin,
        gain=gain.tolist(),model=model,search=search,validation=checks,white_balance_validation=wb_checks,warnings=warnings,
        blocked=sorted(set(blocked)),passed=not blocked,source_status='official_unmodified_assumed',
        samples=[dict(name=s['name'],sha256=s['sha256'],metadata=s['metadata'],corners=s['corners']) for s in shots],
        right_sha256=hashlib.sha256(rt.tobytes()).hexdigest(),left_sha256=None if lt is None else hashlib.sha256(lt.tobytes()).hexdigest(),
        limits=['Offline JPEG proxy, not original ISP pixels','Relative match, not certified absolute colour accuracy','3D ordinary single-shot only; 2D/video/continuous are unchanged'])
    from .comparison import measured_comparison
    comparisons=[measured_comparison(images,s['corners'],np.where(v)[0]+1)
        for images,s,(_,v)in zip(previews,shots,observations)]
    return dict(report=report,right=rt,left=lt,previews=previews,comparisons=comparisons)
