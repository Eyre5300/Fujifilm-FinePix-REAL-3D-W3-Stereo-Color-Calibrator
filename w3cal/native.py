"""Native ARM loader and JPEG handoff with explicit hardware/OS fixtures."""
import struct
import numpy as np
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import *
from . import firmware as fw
REGS=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
R0,R1,R4,R5,R6,R7,R8,R9,R10,FP,SP,PC,LR=[globals()['UC_ARM_REG_'+x] for x in ('R0','R1','R4','R5','R6','R7','R8','R9','R10','FP','SP','PC','LR')]
STACK=0x20018000
STOP=0x2001f000
REC,OUT=0x70a000,0x70b000
def words(*v):return struct.pack('<'+'I'*len(v),*v)

class Loader:
    def __init__(self, payload):
        self.payload = payload
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(0, 0x800000)
        self.uc.mem_map(0x20000000, 0x20000)
        # Vector reset pointer is 8000. Absolute boot pointers such as 8240
        # resolve into this image only with payload 8000 -> RAM 0. This also
        # supplies the candidate L1 table at RAM 4000. ROM transport is mocked.
        self.uc.mem_write(0, self.payload[0x8000:0x18000])
        self.reads, self.boundaries, self.tasks = [], [], []
        for address in (0xd44, 0xdc8, 0x236c, 0x123460, 0x17a24c, 0x17a2d0,
                        0x1b054, 0x1b0b4, 0x17ae68, 0x179708):
            actual=address+0x8000 if address<0x4000 else address
            self.uc.hook_add(UC_HOOK_CODE, self.hook, begin=actual, end=actual)

    def words(self, address, count):
        return list(struct.unpack('<'+'I'*count, self.uc.mem_read(address, count*4)))

    def ret(self, value=0):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, address, size, _):
        actual=address
        if 0x8000<=address<0xc000:address-=0x8000
        args = [uc.reg_read(r) for r in REGS]
        if address == 0xd44:
            self.ret(args[0])  # logical == physical in this synthetic NAND
        elif address == 0xdc8:
            self.ret(0)  # mocked flash-device/mapping token
        elif address in (0x236c, 0x123460):
            if address == 0x236c:
                block, count, token, destination = self.words(args[0], 4)
                assert token == 0
            else:
                block, count, destination = args[:3]
            offset, length = block << 14, count << 14
            assert offset+length <= len(self.payload) and destination+length <= 0x800000
            uc.mem_write(destination, self.payload[offset:offset+length])
            self.reads.append({'boundary': hex(actual), 'payload_offset': hex(offset),
                               'destination': hex(destination), 'length': hex(length)})
            self.ret()
        elif address == 0x179708:
            self.tasks.append(self.words(args[0], 6))
            self.ret()
        else:
            self.boundaries.append({'entry': hex(address), 'arguments': args[:2]})
            self.ret()

    def run(self, entry, args):
        if entry<0x4000:entry+=0x8000
        for reg, value in zip(REGS, args):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, 0x20018000)
        self.uc.reg_write(UC_ARM_REG_LR, STOP)
        self.uc.emu_start(entry, STOP, timeout=10000000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == STOP
        return self.uc.reg_read(UC_ARM_REG_R0)

    def initialize_os_prefix(self):
        """Execute vectors/BSS initialization; stop before scheduler setup."""
        table=bytes(self.uc.mem_read(0x4000,0x4000))
        self.uc.reg_write(UC_ARM_REG_R0,0xde020)
        self.uc.reg_write(UC_ARM_REG_SP,0x20018000)
        self.uc.emu_start(0x10020,0x10930,timeout=10000000)
        assert self.uc.reg_read(UC_ARM_REG_PC)==0x10930
        assert bytes(self.uc.mem_read(0x8000,0x6fc4))==bytes(0x6fc4)
        assert bytes(self.uc.mem_read(0x4000,0x4000))==table

class Worker:
    def words(self,address,n):
            return list(struct.unpack('<'+'I'*n,self.uc.mem_read(address,4*n)))

    def write_words(self,address,v):
            self.uc.mem_write(address,words(*v))

    def execute(self,pc,end):
            self.uc.emu_start(pc,end,timeout=60000000)
            assert self.uc.reg_read(PC)==end,(hex(self.uc.reg_read(PC)),hex(end))

    def run(self,packed,eye=1,dual=2,alt=False,pad=0,capacity=None,again=False,flags=0x4000):
            u=self.uc
            pixels=self.pixels
            height,half,_=packed.shape
            active=half*4;stride=active+pad
            buf=np.full((height,stride),0x69,np.uint8)
            buf[:,:active]=packed.reshape(height,active)
            if not again:
                self.reset()
                u.mem_write(pixels-16,b'Q'*16+buf.tobytes()+b'Z'*16)
            fp=STACK+0x300
            u.mem_write(self.c+0x550,words(dual,2 if alt else 0,0,0x27))
            desc=self.c+(0x3f0 if eye else 0x3d4)
            u.mem_write(desc,words(0,pixels,buf.size if capacity is None else capacity,stride,active,height,flags|(0 if eye else 0x10)))
            u.mem_write(fp-0x5c,bytes(0x30));u.mem_write(fp-0x50,words(OUT))
            for reg,val in ((SP,STACK),(FP,fp),(R5,REC),(R6,eye),(R7,0x6020100),(R8,0),(R9,OUT),(R10,0)):
                u.reg_write(reg,val)
            common=dual!=2 or alt
            endpoint,job=(0x417854,0x6279dc) if common else (0x417e3c,0x627a40)
            self.execute(0x4432f0,endpoint)
            assert bytes(u.mem_read(job,16))==words(half*2,pad//2,height,pixels)
            assert bytes(u.mem_read(pixels-16,16))==b'Q'*16 and bytes(u.mem_read(pixels+buf.size,16))==b'Z'*16
            new=np.frombuffer(u.mem_read(pixels,buf.size),np.uint8).reshape(height,stride)
            assert np.array_equal(new[:,active:],buf[:,active:])
            return new[:,:active].reshape(packed.shape).copy()

    def factory_geometry(self):
            # Original mode-1 second-eye YC allocation and actual width-table call
            # for the 4:3 large JPEG. Run the OEM producer up to ISP submission.
            u=self.uc;desc=self.c+0x3f0;fp=STACK+0x300
            u.mem_write(desc,bytes(u.mem_read(0x5d0de4,28)))
            self.write_words(fp-0xbc,[1]);self.write_words(fp+4,[1])
            self.write_words(self.c+0x71c,[2]);self.write_words(self.c+0x658,[0])
            for reg,val in ((SP,STACK),(FP,fp),(R8,desc),(R10,self.c)):
                u.reg_write(reg,val)
            self.execute(0x412bb0,0x412c9c)
            return self.words(desc,7)

    def __init__(self,loader,frame=0x700000,pixels=0x41000020):
        self.uc=u=Uc(UC_ARCH_ARM,UC_MODE_ARM);self.c=frame;self.pixels=pixels
        u.mem_map(0,0x800000);u.mem_write(0,bytes(loader.uc.mem_read(0,0x800000)))
        u.mem_map(STACK-0x10000,0x20000);u.mem_map((pixels-32)&~4095,0x1801000)
        for pc in (0x445424,0x445670,0x17cf78,0x41ce10,0x41dd78):
            u.mem_write(pc,words(0xe3a00000,0xe12fff1e))
        u.mem_write(0x16b36c,words(0xe3a02000,0xe5812000,0xe12fff1e))
        u.mem_write(0x340084,words(0xe59d300c,0xe5833000,0xe12fff1e))
        u.mem_write(REC,words(frame));u.mem_write(OUT,words(0,0x43100000,0x100000))
    def reset(self):
        saved=STACK+0x600
        self.uc.mem_write(saved,words(*([0x12340000+i for i in range(8)]+[STACK,0x7f0000])))
        self.uc.reg_write(FP,saved+40);self.uc.reg_write(SP,STACK);self.uc.reg_write(R6,self.c)
        self.execute(fw.CTOR,0x7f0000)
        assert self.words(fw.STATE,3)==[self.c,0,0]
