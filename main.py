import sys,json
from pathlib import Path

if __name__=='__main__':
    language=None
    if '--language' in sys.argv:
        language=sys.argv[sys.argv.index('--language')+1]
        if language not in ('zh','en'):raise ValueError('Use --language zh or --language en')
    if '--log' in sys.argv:
        index=sys.argv.index('--log');log=Path(sys.argv[index+1]).open('w',encoding='utf-8',buffering=1)
        sys.stdout=sys.stderr=log;del sys.argv[index:index+2]
    if '--batch' in sys.argv:
        sys.argv.remove('--batch')
        from cli import main
        try:main()
        except Exception as e:
            if '--result-json' in sys.argv:
                path=sys.argv[sys.argv.index('--result-json')+1]
                from w3cal.i18n import translate,load_language
                Path(path).write_text(json.dumps(dict(passed=False,error=translate(e,language or load_language())),ensure_ascii=False),encoding='utf-8')
            raise
    elif '--self-test' in sys.argv:
        from w3cal.app import App
        from PIL import Image,ImageTk
        import cv2,numpy,unicorn
        from w3cal.bundled import read_firmware
        import hashlib,ctypes
        from w3cal.display import window_dpi
        firmware_sha256=hashlib.sha256(read_firmware()).hexdigest()
        app=App(language=language);app.withdraw();app.update();im=ImageTk.PhotoImage(Image.new('RGB',(10,10)))
        ui=dict(scale=app.scale,dpi=window_dpi(app),source_confirmation_absent=not hasattr(app,'stock'),camera_entry_absent=not hasattr(app,'camera'),photo_confirmation_absent=not hasattr(app,'confirm'))
        ui.update(language=app.language,primary=app.primary['text'],title=app.title())
        if sys.platform=='win32':
            api=ctypes.windll.user32;api.GetThreadDpiAwarenessContext.restype=ctypes.c_void_p
            ui['per_monitor_v2']=bool(api.AreDpiAwarenessContextsEqual(ctypes.c_void_p(api.GetThreadDpiAwarenessContext()),ctypes.c_void_p(-4)))
            assert ui['per_monitor_v2'],'Manifest did not enable native high-DPI rendering'
        app.destroy()
        Path(sys.argv[sys.argv.index('--self-test')+1]).write_text(json.dumps(dict(passed=True,numpy=numpy.__version__,opencv=cv2.__version__,unicorn=unicorn.__version__,bundled_firmware_sha256=firmware_sha256,ui=ui)))
    else:
        from w3cal.app import main
        main(language=language)
