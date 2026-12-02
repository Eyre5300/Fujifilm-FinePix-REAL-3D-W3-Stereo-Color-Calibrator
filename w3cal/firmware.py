"""W3 1.21-only pure-colour patch assembler. Input is explicitly supplied."""
import hashlib, struct, threading
from .container import parse_sections
SOURCE_HASH='5cdaa70342e5a16fbcf5c0838dcf0ca98020210470ad343412908c0ec333a4a4'
W=struct.Struct('<I')
DELTA=0x69da4
ANCHOR,TEMP,BLOCK=0x6121e4,0x695860,0x5a8000
START,TEMPLATE=TEMP+0x200,TEMP+0x3b0
FLASH,DEST,FULL,KEEP=0x5f8000,0x3e000,0x23,0x22
PRIVATE,END=DEST+(KEEP<<14),DEST+(FULL<<14)
TRIM=PRIVATE
INTERPOLATE=PRIVATE+0x2c0
RESIDUAL=PRIVATE+0x590
LEFT_TABLE=PRIVATE+0x3590
STATE=PRIVATE+0x3b90
DITHER=STATE+0x10
RESET=STATE+0x30
MAGIC=0x57334331
SITE,ORIGINAL,CTOR=0x44336c,0x44baf4,0x40ea88
SOURCE=ROM=PAYLOAD=b''
BUILD_LOCK=threading.Lock()
COMMON_WB=False

def reset():
    a=ArmCode(RESET)
    a.emit(0xe92d000e,0xe10f3000,0xe38320c0,0xe121f002)
    a.literal(1,STATE);st(a,6,1);a.emit(0xe3a02000);st(a,2,1,4);st(a,2,1,8)
    a.emit(0xe121f003,0xe8bd000e,0xe24bd028,0xe89daff0)
    return a.finish()

def interpolation():
    # r0 packed Y0 Y1 Cb Cr, r1 threshold, r2 LUT, r3 grid shift (4/5).
    a=ArmCode(INTERPOLATE)
    a.emit(0xe92d4ff0,0xe24dd030)
    st(a,0,13);st(a,1,13,4);st(a,2,13,36);st(a,3,13,40)
    a.emit(0xe1a0c003,0xe20020ff,0xe1a03420,0xe20330ff,0xe0822003,0xe2822001,0xe1a020a2,
           0xe1a03820,0xe20330ff,0xe1a04c20)
    cmp(a,12,5);a.branch('small',0)
    a.emit(0xe1a08222,0xe1a08408,0xe1a00223,0xe1888200,0xe1a00224,0xe1888000,
           0xe3a05c01,0xe3a06010,0xe3a07001,0xe3a0b010)
    for reg,step in ((2,5),(3,6),(4,7)):
        cmp(a,reg,240);a.emit(0x23a00000|step<<12,0xe200000f|reg<<16|reg<<12,0x23a00000|reg<<12)
    a.branch('sort')
    a.label('small')
    a.emit(0xe1a082a2,0xe1a08308,0xe1a002a3,0xe1888180,0xe1a002a4,0xe1888000,
           0xe3a05040,0xe3a06008,0xe3a07001,0xe3a0b020)
    for reg,step in ((2,5),(3,6),(4,7)):
        cmp(a,reg,224);a.emit(0x23a00000|step<<12,0xe200001f|reg<<16|reg<<12,0x23a00000|reg<<12)
    a.label('sort')
    for x,y,s,t in ((2,3,5,6),(3,4,6,7),(2,3,5,6)):
        equal(a,x,y)
        for dest,src in ((0,x),(x,y),(y,0),(0,s),(s,t),(t,0)):a.emit(0xb1a00000|dest<<12|src)
    a.emit(0xe04b0002);st(a,0,13,8)
    a.emit(0xe0420003);st(a,0,13,12)
    a.emit(0xe0430004);st(a,0,13,16);st(a,4,13,20)
    for reg,off in ((5,24),(6,28),(7,32)):
        a.emit(0xe0800080|reg<<16|reg);st(a,0,13,off)
    a.emit(0xe0888088);ldr(a,4,13,36)
    a.emit(0xe0844008,0xe3a05000,0xe3a06000,0xe3a07000)
    for i in range(4):
        ldr(a,0,13,8+4*i)
        a.emit(0xe1d410d0,0xe1d420d1,0xe1d430d2,0xe0255091,0xe0266092,0xe0277093)
        if i<3:ldr(a,0,13,24+4*i);a.emit(0xe0844000)
    ldr(a,1,13,4);ldr(a,2,13,40)
    a.emit(0xe2423001,0xe1a01311,0xe2822003)
    for reg in (5,6,7):
        a.emit(0xe0800001|reg<<16|reg<<12,0xe1a00250|reg<<12|reg)
    ldr(a,0,13)
    a.emit(0xe20010ff,0xe1a02420,0xe20220ff,0xe1a03820,0xe20330ff,0xe1a04c20,
           0xe0811005,0xe0822005,0xe0833006,0xe0844007)
    for reg in (1,2,3,4):
        cmp(a,reg,0);a.emit(0xb3a00000|reg<<12);cmp(a,reg,255);a.emit(0xc3a000ff|reg<<12)
    a.emit(0xe1810402,0xe1800803,0xe1800c04,0xe28dd030,0xe8bd8ff0)
    code=a.finish();assert len(code)<=RESIDUAL-INTERPOLATE
    return code

def residual_fragment(a):
    a.emit(0xe5950000,0xe20010ff,0xe1a02420,0xe20220ff,0xe0813002)
    cmp(a,3,0);a.branch('next',0)
    a.emit(0xe283b002,0xe35b0c02);a.branch('next',0)
    a.emit(0xe04a3005,0xe1a03123,0xe2033003,0xe208b003,0xe183310b)
    a.literal(11,DITHER);a.emit(0xe7db1003,0xe1a02009,0xe3a03004)
    a.literal(12,LEFT_TABLE);equal(a,9,12);a.emit(0x03a03005)
    a.call(INTERPOLATE);a.emit(0xe5850000)

def build(source,right,left=None,minor=0x22):
    global SOURCE,ROM,PAYLOAD,COMMON_WB
    if hashlib.sha256(source).hexdigest()!=SOURCE_HASH:
        raise ValueError('请选择未修改的 W3 官方 1.21 FPUPDATE.DAT；文件哈希不匹配。')
    if len(right)!=12288 or (left is not None and len(left)!=1536):
        raise ValueError('校正表尺寸错误')
    if any(abs(x)>120 for x in struct.unpack('12288b',right)):
        raise ValueError('右眼校正超过范围')
    if left and any(abs(x)>120 for x in struct.unpack('1536b',left)):
        raise ValueError('左眼校正超过范围')
    if not 0x22<=minor<0x40 or minor%16>9:raise ValueError('版本号必须为 1.22–1.39')
    with BUILD_LOCK:
        SOURCE=source;ROM=bytes(x^255 for x in source);PAYLOAD=ROM[0x25c:0x16a027c];COMMON_WB=left is not None
        assert W.unpack_from(ROM,CTOR-DELTA)[0]==0xe24bd028
        assert W.unpack_from(ROM,CTOR+4-DELTA)[0]==0xe89daff0
        data,edits,parts=image([('tetrahedral_interpolation',INTERPOLATE,interpolation()),
            ('right_q3',RESIDUAL,right),('left_wb_q3',LEFT_TABLE,left or bytes(1536)),
            ('rounding',DITHER,bytes([0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5]))],minor)
        assert all(x['checksum_valid'] for x in parse_sections(data))
        mask=bytearray(len(data))
        for e in edits:mask[e['file_offset']:e['file_offset']+e['length']]=bytes([1])*e['length']
        assert all(a==b or ok for a,b,ok in zip(source,data,mask))
        return data,edits,parts

def branch(pc, target, link=False, condition=14):
    d = target - pc - 8
    assert d % 4 == 0 and -(1 << 25) <= d < (1 << 25)
    return condition << 28 | (0x0b000000 if link else 0x0a000000) | ((d // 4) & 0xffffff)

class ArmCode:
    def __init__(self, base):
        self.base, self.code, self.labels = base, [], {}

    def emit(self, *words):
        self.code.extend(words)

    def label(self, name):
        self.labels[name] = len(self.code)

    def branch(self, name, condition=14):
        self.code.append(('branch', name, condition))

    def literal(self, reg, value):
        self.code.append(('literal', reg, value))

    def call(self, address):
        self.literal(12, address)
        self.emit(0xe1a0e00f, 0xe1a0f00c)

    def finish(self):
        result = list(self.code)
        for i, item in enumerate(self.code):
            if not isinstance(item, tuple):
                continue
            kind, arg, value = item
            if kind == 'branch':
                result[i] = branch(self.base + 4*i, self.base + 4*self.labels[arg], condition=value)
            else:
                offset = (len(result) - i - 2) * 4
                assert 0 <= offset < 4096
                result[i] = 0xe59f0000 | arg << 12 | offset
                result.append(value)
        return struct.pack('<' + 'I'*len(result), *result)

def cmp(a, reg, value):
    assert 0 <= value <= 255
    a.emit(0xe3500000 | reg << 16 | value)

def equal(a, r, s):
    a.emit(0xe1500000 | r << 16 | s)

def ldr(a, reg, base, offset=0):
    assert 0 <= offset < 4096
    a.emit(0xe5900000 | base << 16 | reg << 12 | offset)

def st(a, reg, base, offset=0):
    assert 0 <= offset < 4096
    a.emit(0xe5800000 | base << 16 | reg << 12 | offset)

def bootstrap(length):
    a = ArmCode(START)
    a.emit(0xe92d41f0)
    a.literal(4, ANCHOR)
    a.literal(5, MAGIC)
    a.literal(7, PRIVATE)
    a.emit(0xe5940000, 0xe1500005)
    a.branch('reuse', 0)
    a.emit(0xe3500000)
    a.branch('bad', 1)
    a.emit(0xe5943004, 0xe3530000)
    a.branch('bad', 1)
    a.emit(0xe1a00007)
    a.literal(1, TEMPLATE)
    a.literal(2, length)
    a.call(0x178eb4)
    for cache in (0x1b0b4, 0x1b054):
        a.emit(0xe1a00007)
        a.literal(1, length)
        a.call(cache)
    a.branch('install')
    a.label('reuse')
    a.emit(0xe5943004, 0xe1530007)
    a.branch('bad', 1)
    a.label('install')
    # Preflight both instructions before publishing either branch.
    for pc, replacement in hooks():
        a.literal(0, pc)
        a.emit(0xe5901000)
        a.literal(2, W.unpack_from(ROM, pc-DELTA)[0])
        equal(a, 1, 2)
        a.branch(f'ok{pc}', 0)
        a.literal(2, replacement)
        equal(a, 1, 2)
        a.branch('bad', 1)
        a.label(f'ok{pc}')
    for pc, replacement in hooks():
        a.literal(6, pc)
        a.literal(1, replacement)
        st(a, 1, 6)
        for cache in (0x1b0b4, 0x1b054):
            a.emit(0xe1a00006, 0xe3a01004)
            a.call(cache)
    a.emit(0xe5847004, 0xe5845000, 0xe3a00000)
    a.branch('status')
    a.label('bad')
    a.emit(0xe3e0000c)
    a.label('status')
    a.emit(0xe5840008, 0xe8bd81f0)
    return a.finish()

def hooks():
    assert W.unpack_from(ROM, SITE-DELTA)[0] == branch(SITE, ORIGINAL, True)
    return [(SITE, branch(SITE, TRIM, True)), (CTOR, branch(CTOR, RESET))]

def image(extra_parts=(), minor=0x22):
    data, edits = bytearray(SOURCE), []

    def edit(offset, expected, new, label, inverted=True):
        assert len(expected) == len(new)
        encode = lambda v: bytes(x ^ 255 for x in v) if inverted else v
        assert bytes(data[offset:offset+len(expected)]) == encode(expected), label
        data[offset:offset+len(new)] = encode(new)
        edits.append(dict(file_offset=offset, length=len(new), reason=label))

    def payload_edit(p, old, new, label):
        edit(0x25c+p, old, new, label)

    # Native resource data ends far below the single reserved, wholly FF block.
    resource = PAYLOAD[FLASH:FLASH+(FULL << 14)]
    assert len(resource.rstrip(b'\xff')) == 0x765d8
    assert resource[KEEP << 14:] == b'\xff' * (END-PRIVATE)
    edit(0x122504-DELTA, W.pack(FULL), W.pack(KEEP), 'reserve final padded common-resource block')
    payload_edit(0x74010, struct.pack('<II', 0x612200, 0x15ba80),
                 struct.pack('<II', ANCHOR, 0x15ba9c), 'clear 28-byte loader anchor in existing BSS gap')
    old = [0xe1a03906,0xe1a03923,0xe3530000,0x0a00001a,0xe280002e,0xe3e01000,0xeb016194,
           0xe3500000,0x13e000fe,0x189dadf0,0xe08a0007,0xe3a01001,0xe59f2058,0xeb000612,
           0xe2508000,0x1a000009,0xe1a05906,0xe1a05925,0xe0844707,0xe1a00004,0xe59f1038,
           0xe1a02005,0xeb015c9e,0xe3c40101,0xe1a01005,0xebfbe51b]
    lit = lambda pc, reg: 0xe59f0000 | reg << 12 | (0x121c6c-pc-8)
    new = [0xe3a0002e,0xe3e01000,branch(0x121be4,0x17a24c,True),0xe3500000,
           0x13e000fe,0x189dadf0,0xe08a0007,0xe3a01001,lit(0x121bfc,2),
           branch(0x121c00,0x123460,True),0xe2508000,branch(0x121c08,0x121c44,condition=1),
           lit(0x121c0c,0),0xe3a01901,branch(0x121c14,0x1b054,True),0xe1a00000,
           0xe3a05f79,0xe0844707,0xe1a00004,lit(0x121c28,1),0xe1a02005,
           branch(0x121c30,0x178eb4,True),0xe3c40101,0xe1a01005,
           branch(0x121c3c,0x1b0b4,True),branch(0x121c40,START,True)]
    assert len(old) == len(new) == 26
    edit(0x121bdc-DELTA, struct.pack('<26I', *old), struct.pack('<26I', *new), 'run colour bootstrap after exact native 484-byte tail copy')
    parts = sorted([('right_yc_trim', TRIM, trim()), 
             ('capture_dedup_state', STATE, bytes(12)), ('constructor_epilogue', RESET, reset()),
             *extra_parts], key=lambda part: part[1])
    blob = bytearray(parts[-1][1]-PRIVATE + len(parts[-1][2]))
    for (name, pc, code), following in zip(parts, parts[1:]+[('', PRIVATE+len(blob), b'')]):
        assert pc+len(code) <= following[1], name
        blob[pc-PRIVATE:pc-PRIVATE+len(code)] = code
    for offset, code, name in ((START-TEMP, bootstrap(len(blob)), 'bootstrap'), (TEMPLATE-TEMP, bytes(blob), 'colour-only payload')):
        assert 0x1e4 <= offset and offset+len(code) <= (TEMPLATE-TEMP if name == 'bootstrap' else 0x4000)
        payload_edit(BLOCK+offset, b'\xff'*len(code), code, name)
    assert 0x22 <= minor < 0x40 and minor % 16 < 10
    edit(0x208, W.pack(0x21), W.pack(minor), f'update header version 1.{minor:02x}', False)
    for pc, old, new in ((0x11b464,0xe2833020,0xe2833000+minor-1),(0x11b46c,0xe2433021,0xe2433000+minor)):
        edit(pc-DELTA, W.pack(old), W.pack(new), f'fallback body version 1.{minor:02x}')
    checksum = parse_sections(data)[0]['calculated_checksum']
    edit(0x20c, SOURCE[0x20c:0x210], W.pack(checksum), 'main checksum', False)
    assert len(data) == len(SOURCE)
    return bytes(data), edits, parts


def trim():
    a = ArmCode(TRIM)
    a.emit(0xe92d5000)
    a.call(ORIGINAL)
    a.emit(0xe92d5fff)
    cmp(a,6,1)
    a.branch('out',8 if COMMON_WB else 1)
    cmp(a, 8, 0)
    a.branch('out', 1)
    cmp(a, 10, 0)
    a.branch('out', 1)
    ldr(a, 0, 5)
    ldr(a, 1, 0, 0x550)
    cmp(a, 1, 2)
    a.branch('out', 1)
    cmp(a,6,0)
    a.emit(0x02801ff5,0x12801e3f)
    equal(a, 1, 4)
    a.branch('out', 1)
    a.literal(10, STATE)
    ldr(a, 1, 10)
    equal(a, 1, 0)
    a.branch('out', 1)
    a.emit(0xe08aa106)
    a.literal(9,LEFT_TABLE);cmp(a,6,1);a.literal(1,RESIDUAL);a.emit(0x01a09001)
    ldr(a, 5, 4, 4)
    ldr(a, 6, 4, 12)
    ldr(a, 7, 4, 16)
    ldr(a, 8, 4, 20)
    saved_buffer = 4
    ldr(a, 1, 10, saved_buffer)
    equal(a, 1, 5)
    a.branch('out', 0)
    a.emit(0xe3150003, 0x3160003, 0x3170003)
    a.branch('out', 1)
    for reg, limit in ((6, 0x4000), (7, 0x2000), (8, 0x1000)):
        cmp(a, reg, 0)
        a.branch('out', 0)
        a.literal(1, limit)
        equal(a, reg, 1)
        a.branch('out', 8)
    equal(a, 7, 6)
    a.branch('out', 8)
    a.emit(0xe2481001, 0xe0227691)
    ldr(a, 1, 4, 8)
    equal(a, 2, 1)
    a.branch('bounds_ok', 9)
    a.emit(0xe0030798)
    equal(a, 3, 1)
    a.branch('out', 1)
    ldr(a, 3, 4, 24)
    a.emit(0xe3130901)
    a.branch('out', 0)
    a.emit(0xe0953002)
    a.branch('out', 2)
    for pc in (0x5d0b7c, 0x5d0dc8, 0x5d0de4, 0x5d1068, 0x5d1084):
        base, capacity, stride, row, height, flags = struct.unpack_from('<6I', ROM, pc - DELTA + 4)
        assert stride == row == 0x1d28 and capacity == stride * height and (flags == 0x4000)
        a.literal(1, base)
        equal(a, 5, 1)
        a.branch(f'skip{pc}', 3)
        a.literal(1, base + capacity)
        equal(a, 3, 1)
        a.branch('bounds_ok', 9)
        a.label(f'skip{pc}')
    a.branch('out')
    a.label('bounds_ok')
    a.literal(1, 0x40000000)
    equal(a, 5, 1)
    a.branch('out', 3)
    a.emit(0xe0951002)
    a.branch('out', 2)
    a.literal(2, 0x48000000)
    equal(a, 1, 2)
    a.branch('out', 8)
    st(a, 5, 10, saved_buffer)
    a.emit(0xe0466007)
    a.label('row')
    a.emit(0xe085a007)
    a.label('pair')
    residual_fragment(a)
    a.label('next')
    a.emit(0xe2855004)
    equal(a, 5, 10)
    a.branch('pair', 3)
    a.emit(0xe0855006, 0xe2588001)
    a.branch('row', 1)
    a.emit(0xee070f9a)
    a.label('out')
    a.emit(0xe8bd5fff, 0xe8bd9000)
    code=a.finish();assert len(code)<=INTERPOLATE-TRIM
    return code
