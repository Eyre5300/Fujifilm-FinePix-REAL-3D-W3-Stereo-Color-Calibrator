"""Verification runs on the exact built bytes before an update is exported."""
from .i18n import msg,translate
import hashlib,itertools,struct
import numpy as np
from . import firmware as fw
from .container import parse_sections
from .native import Loader,Worker,words
from .calibration import apply
from .native_checksum import NativeChecksum

def load(data,parts):
    payload=parse_sections(data)[0]['data'];m=Loader(payload)
    assert m.run(0xb2c,[0x74000,0xde000])==0
    assert m.run(0x900,[0])==0
    m.initialize_os_prefix();m.run(0xde020,[])
    assert m.words(fw.ANCHOR,7)==[0]*7
    assert m.run(0x1224dc,[])==0
    assert m.run(0x121b64,[])==0
    assert m.words(fw.ANCHOR,3)==[fw.MAGIC,fw.PRIVATE,0]
    for name,pc,body in parts:assert bytes(m.uc.mem_read(pc,len(body)))==body,name
    baseline=bytes(m.uc.mem_read(fw.PRIVATE,fw.END-fw.PRIVATE))
    for lang in range(31):
        assert m.run(0x12250c,[lang])==0
        assert bytes(m.uc.mem_read(fw.PRIVATE,fw.END-fw.PRIVATE))==baseline
    assert m.run(0x121b64,[])==0
    assert bytes(m.uc.mem_read(fw.PRIVATE,fw.END-fw.PRIVATE))==baseline
    return m

def verify(data,parts,right,left=None,full=None,progress=lambda s:None):
    progress(msg('执行固件原生加载器、语言切换和 JPEG 交接验证'))
    sections=parse_sections(data)
    assert all(s['checksum_valid'] for s in sections)
    checksum=NativeChecksum().original(sections,data)
    progress(msg('固件原生校验和通过；执行加载器'))
    loader=load(data,parts);worker=Worker(loader)
    progress(msg('加载器通过；执行两眼插值和保护检查'))
    rng=np.random.default_rng(2240)
    fixtures=[rng.integers(0,256,(17,23,4),dtype='uint8')]
    for size in (16,8):
        vals=np.arange(size)*(256//size)
        y,u,v=np.meshgrid(vals,vals,vals,indexing='ij')
        center=np.stack((y,y,u,v),axis=-1).reshape(8,-1,4)
        fixtures.append(center.astype('uint8'))
        for f in itertools.permutations((3,8,13)):
            fixtures.append((center+np.array([f[0],f[0],f[1],f[2]])).clip(0,255).astype('uint8'))
    for i,p in enumerate(fixtures):
        for eye,table in ((1,right),(0,left)):
            want=p if table is None else apply(p,table)
            for alt in (False,True):
                got=worker.run(p,eye=eye,pad=12,alt=alt)
                assert np.array_equal(got,want),('ARM/reference',i,eye,np.argwhere(got!=want)[:5])
                assert np.array_equal(worker.run(p,eye=eye,pad=12,alt=alt,again=True),want),'duplicate'
            for args in (dict(dual=1),dict(capacity=p.nbytes-1),dict(pad=12,capacity=p.nbytes,flags=0)):
                assert np.array_equal(worker.run(p,eye=eye,**args),p),'bounds/mode'
    # Sequential eye handoffs in one capture must use independent dedup slots.
    p=fixtures[0];a=worker.run(p,eye=0)
    worker.uc.mem_write(worker.pixels,p.tobytes())
    b=worker.run(p,eye=1,again=True)
    assert np.array_equal(b,apply(p,right))
    if full is not None:
        progress(msg('逐字节验证完整照片的 ARM 输出'))
        for eye,table in ((1,right),(0,left)):
            p=full[eye];want=p if table is None else apply(p,table)
            assert np.array_equal(worker.run(p,eye=eye),want),'full frame'
    return dict(passed=True,firmware_sha256=hashlib.sha256(data).hexdigest(),all_sections_checksum=True,native_checksum=checksum,
        native_loader=True,language_reloads=31,grid_cells_and_tetrahedra=True,
        left_unchanged=left is None,independent_eye_state=True,bounds_padding_and_2d=True,
        full_frames=full is not None,
        limitations=['NAND/ECC, RTOS scheduling, ISP/JPEG hardware and cache coherence are fixtures; no physical-camera test.'])
