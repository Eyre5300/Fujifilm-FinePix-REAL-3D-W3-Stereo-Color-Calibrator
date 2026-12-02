import hashlib,json,re,tempfile,shutil,os
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from .firmware import build,SOURCE_HASH
from .verification import verify
from .bundled import read_firmware
from . import __version__
from .comparison import comparison_image

def preview_image(images,width=480):
    thumbs=[]
    for image in images:
        im=Image.fromarray(image);im.thumbnail((width,round(width*.75)));thumbs.append(im)
    out=Image.new('RGB',(width*len(thumbs),max(i.height for i in thumbs)+38),'#f1f3f6')
    d=ImageDraw.Draw(out)
    try:font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
    except OSError:font=ImageFont.load_default()
    labels=['左眼原图','左眼目标','右眼原图（等质量重压缩）','右眼校正预测']
    for i,im in enumerate(thumbs):out.paste(im,(i*width,38));d.text((i*width+10,8),labels[i],fill='#182333',font=font)
    return out

def export(result,source_path,output_parent,camera,version,full=None,progress=lambda s:None):
    if not result['report']['passed']:raise ValueError('照片验证没有通过，不能生成固件。请查看具体未通过项。')
    camera=camera.strip() or Path(result['report']['samples'][0]['name']).stem
    if not re.fullmatch(r'1\.(2[2-9]|3[0-9])',version):raise ValueError('版本号范围为 1.22–1.39。')
    source=read_firmware(source_path)
    # Detect result/lookup corruption rather than exporting a stale model.
    for key in ('right','left'):
        table=result[key];expected=result['report'][key+'_sha256']
        if table is not None and hashlib.sha256(table.tobytes()).hexdigest()!=expected:raise ValueError('校正结果已改变，请重新分析。')
    minor=int(version.split('.')[1],16)
    data,edits,parts=build(source,result['right'].tobytes(),None if result['left'] is None else result['left'].tobytes(),minor)
    native=verify(data,parts,result['right'],result['left'],full,progress)
    digest=hashlib.sha256(data).hexdigest()
    safe=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',camera).strip('. ')[:60] or 'camera'
    parent=Path(output_parent);parent.mkdir(parents=True,exist_ok=True)
    destination=parent/f'W3-{safe}-{version}-{digest[:8]}'
    if destination.exists():raise ValueError('此版本结果目录已存在；保留现有文件，请选择其他输出目录或版本号。')
    stage=Path(tempfile.mkdtemp(prefix='.w3cal-',dir=parent))
    try:
        (stage/'FPUPDATE.DAT').write_bytes(data)
        report=dict(result['report'],camera=camera,version=version,firmware_sha256=digest,tool_version=__version__,
            base_source='bundled' if source_path is None else 'explicit',
            original_firmware_sha256=SOURCE_HASH,firmware_verification=native,edits=edits)
        (stage/'calibration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        for key in ('right','left'):
            if result[key] is not None:(stage/(key+'.lut')).write_bytes(result[key].tobytes())
        for i,images in enumerate(result['previews']):preview_image(images).save(stage/f'preview-{i+1}.jpg',quality=95)
        for i,patches in enumerate(result.get('comparisons',[])):
            comparison_image(patches).save(stage/f'color-comparison-{i+1}.png')
        (stage/'SHA256.txt').write_text(digest+'  FPUPDATE.DAT\n',encoding='utf-8')
        mode='只匹配左右眼，左眼不变' if result['left'] is None else f"左右眼对齐及共同白平衡，校准光源标签 {report['kelvin']} K"
        (stage/'使用说明.txt').write_text(f'''W3 左右眼校色工具 {__version__} — 离线验证候选固件
机身：{camera}   版本：{version}
模式：{mode}
只适用于此机身。以官方 1.21 为底包，不含 RAW、菜单或诊断功能。
仅普通 3D 单张照片路径；2D、视频、连续拍摄不在校正范围。
此校正表固定应用，不根据拍摄光源自动切换。光源色温不是通过 JPEG 测得的绝对色温。
文件与 ARM 运算验证通过；硬件缓存、实际 ISP/JPEG 和刷机过程未由离线测试证明。
按照相机官方升级流程使用 FPUPDATE.DAT；本程序不复制到存储卡、不刷机。
版本号须与当前机身版本不同。calibration.json 记录样片哈希、参数、验证范围。
建议先保留官方固件和当前专用固件；不同人的参数不可互相套用。
分享程序时无需分享此机身固件、预览或照片。
''',encoding='utf-8')
        assert hashlib.sha256((stage/'FPUPDATE.DAT').read_bytes()).hexdigest()==digest
        os.replace(stage,destination)
    except Exception:
        shutil.rmtree(stage)
        raise
    return destination
