"""Explicit, per-window language selection; numerical data never uses UI labels."""
import ctypes,json,locale,os,tempfile
from pathlib import Path
from ._messages import EN

LANGUAGES={'zh':'中文','en':'English'}

class Message(str):
    def __new__(cls,key,*values,language='zh'):
        template=EN.get(key,key) if language=='en' else key
        rendered=[translate(v,language) for v in values]
        obj=super().__new__(cls,template.format(*rendered) if values else template)
        obj.key=key;obj.values=values
        return obj

def msg(key,*values,language='zh'):return Message(key,*values,language=language)

def translate(value,language):
    if isinstance(value,Message):return msg(value.key,*value.values,language=language)
    if isinstance(value,Exception):
        if len(value.args)==1:return translate(value.args[0],language)
        return str(value)
    if isinstance(value,str):return msg(value,language=language)
    if isinstance(value,list):return [translate(x,language) for x in value]
    if isinstance(value,dict):return {k:translate(v,language) for k,v in value.items()}
    return value

def system_language():
    try:
        # Windows display language, not region/number-format locale.
        if os.name=='nt':return 'zh' if ctypes.windll.kernel32.GetUserDefaultUILanguage()&0x3ff==4 else 'en'
        return 'zh' if (locale.getlocale()[0] or '').lower().startswith('zh') else 'en'
    except (OSError,AttributeError,ValueError):return 'en'

def settings_path():
    return Path(os.environ.get('LOCALAPPDATA',Path.home()/'.config'))/'FujifilmW3StereoCalibrator'/'settings.json'

def load_language(path=None):
    try:
        code=json.loads(Path(path or settings_path()).read_text(encoding='utf-8')).get('language')
        if code in LANGUAGES:return code
    except (OSError,ValueError,AttributeError):pass
    return system_language()

def save_language(language,path=None):
    if language not in LANGUAGES:raise ValueError('Unsupported language')
    path=Path(path or settings_path());path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.settings-',suffix='.json',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as file:json.dump({'language':language},file)
        os.replace(name,path)
    finally:
        if Path(name).exists():Path(name).unlink()

def project_kelvin(value):
    """Accept language-neutral v3 and older v1/v2 project labels."""
    if value is None or value in ('仅对齐左右眼','Match eyes only') or isinstance(value,str) and value.startswith('不选择'):return None
    if isinstance(value,bool):raise ValueError('Invalid light-source temperature')
    if isinstance(value,str):
        fields=value.split()
        if len(fields)!=2 or fields[1]!='K':raise ValueError('Invalid light-source temperature')
        value=int(fields[0])
    if not isinstance(value,int) or not 2000<=value<=12000:raise ValueError('Invalid light-source temperature')
    return value
