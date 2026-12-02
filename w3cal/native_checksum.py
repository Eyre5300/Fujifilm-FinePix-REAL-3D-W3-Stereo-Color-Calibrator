from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import *
import struct
from . import firmware as fw
from .container import complement_sum
PAYLOAD_BASE=0x25c
class NativeChecksum:
    def __init__(self):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(0x350000, 0x10000)
        self.uc.mem_write(0x350000, fw.ROM[0x350000-fw.DELTA:0x360000-fw.DELTA])
        self.uc.mem_map(0x179000, 0x1000)
        self.uc.mem_map(0x6fd000, 0x1000)
        self.uc.mem_map(0x10000000, 0x10000)
        self.uc.mem_map(0x20000000, 0x10000)
        self.uc.mem_map(0x40000000, 0x1700000)
        self.yields = 0
        # Hook only the scheduler boundary, leaving every byte operation and
        # all loop instructions native. No per-instruction Python callback.
        self.uc.hook_add(UC_HOOK_CODE, self.yield_hook, begin=0x179a58, end=0x179a58)

    def yield_hook(self, uc, address, size, _):
        assert uc.reg_read(UC_ARM_REG_R0) == 1
        self.yields += 1
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def words(self, address, values):
        self.uc.mem_write(address, struct.pack('<'+'I'*len(values), *values))

    def run(self, entry, args):
        for reg, arg in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            self.uc.reg_write(reg, arg)
        self.uc.reg_write(UC_ARM_REG_SP, 0x2000f000)
        self.uc.reg_write(UC_ARM_REG_LR, 0x1000f000)
        self.uc.emu_start(entry, 0x1000f000, timeout=60000000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == 0x1000f000, 'Native checksum did not return'
        return self.uc.reg_read(UC_ARM_REG_R0)

    def original(self, entries, container):
        self.uc.mem_write(0x10000000, container[:PAYLOAD_BASE])
        pointers = []
        for e in entries:
            ptr = 0x40000000+e['offset']-PAYLOAD_BASE
            pointers.append(ptr)
            self.uc.mem_write(ptr, container[e['offset']:e['offset']+e['length']])
        self.words(0x10001000, pointers)
        self.words(0x6fd20c, [3])
        status = self.run(0x3560d0, [0x10001000, 0x10000000])
        assert status == 0
        for ptr, e in zip(pointers, entries):
            assert bytes(self.uc.mem_read(ptr, e['length'])) == e['data']
        return {'entry': '0x3560d0', 'status': status, 'scheduler_yields': self.yields,
                'main_decoded_in_place_exactly': True, 'trailing_sections_not_inverted': True}

    def small_cases(self):
        results = []
        for inverted in (False, True):
            for length in (0, 1, 447, 65539):
                clear = bytes((i*17+39) & 255 for i in range(length))
                checksum = complement_sum(clear)
                for valid in (True, False):
                    expected = checksum if valid else checksum ^ 1
                    self.uc.mem_write(0x40000000, bytes(x ^ 255 for x in clear) if inverted else clear)
                    if inverted:
                        self.words(0x1000020c, [expected])
                        self.words(0x10000240, [length])
                        status = self.run(0x356a54, [0x40000000, 0x10000000])
                    else:
                        status = self.run(0x356ad4, [0x40000000, length, expected])
                    assert status == (0 if valid else 5)
                    assert bytes(self.uc.mem_read(0x40000000, length)) == clear
                    results.append({'inverted': inverted, 'length': length,
                                    'checksum_correct': valid, 'status': status})
        return results
