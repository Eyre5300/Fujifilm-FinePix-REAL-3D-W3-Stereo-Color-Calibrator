"""Resolve the pinned official base from application resources, never from cwd."""
import hashlib
from pathlib import Path
from .firmware import SOURCE_HASH

def firmware_path():
    return Path(__file__).resolve().parent/'assets'/'FPUPDATE.DAT'

def read_firmware(path=None):
    source=firmware_path() if path is None else Path(path)
    try:
        data=source.read_bytes()
    except OSError as error:
        if path is None:
            raise ValueError('内置官方底包缺失或无法读取，请重新解压完整程序包。') from error
        raise ValueError('无法读取指定底包：'+str(source)) from error
    if hashlib.sha256(data).hexdigest()!=SOURCE_HASH:
        raise ValueError('官方底包完整性校验失败，请重新解压完整程序包。')
    return data
