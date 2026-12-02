"""Unicorn compatibility for THIS application's unsigned PyInstaller executable.

Unicorn 2.1.4 cannot run in a CFG process (upstream issue #2281).
This sets the generated app's PE opt-in flags to match normal CPython. It
changes no system policy, installed program, dependency DLL, or camera image.
Rebuilding PyInstaller's bootloader with --no-cfg is an alternative.
"""
from pathlib import Path
import hashlib,struct,sys
import pefile

def prepare(path):
    path=Path(path)
    if path.name!='W3StereoCalibrator.exe':raise ValueError('Only the generated W3StereoCalibrator.exe is supported')
    data=path.read_bytes()
    if b'MEI\014\013\012\013\016' not in data:raise ValueError('Not a PyInstaller bundle')
    pe=pefile.PE(data=data);offset=pe.OPTIONAL_HEADER.get_field_absolute_offset('DllCharacteristics')
    checksum_offset=pe.OPTIONAL_HEADER.get_field_absolute_offset('CheckSum')
    flag=pe.OPTIONAL_HEADER.DllCharacteristics
    if not flag&0x4000:return
    # Preserve NX/DEP, ASLR, high-entropy VA, and all other flags.
    assert flag&0x160==0x160
    out=bytearray(data);struct.pack_into('<H',out,offset,flag&~0x4000)
    patched=pefile.PE(data=bytes(out));struct.pack_into('<I',out,checksum_offset,patched.generate_checksum())
    allowed=set(range(offset,offset+2))|set(range(checksum_offset,checksum_offset+4))
    assert all(a==b or i in allowed for i,(a,b) in enumerate(zip(data,out)))
    assert len(data)==len(out)
    path.write_bytes(out)
    print('Prepared app-local Unicorn compatibility:',hashlib.sha256(out).hexdigest())

if __name__=='__main__':prepare(sys.argv[1])
