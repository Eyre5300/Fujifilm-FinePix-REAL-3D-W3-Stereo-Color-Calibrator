"""DPI setup before Tk creates any native windows; no system setting changes."""
import ctypes,sys

def enable_dpi_awareness():
    if sys.platform!='win32':return
    try:
        # A frozen build also declares PerMonitorV2 in its manifest.
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError,OSError):
        try:ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError,OSError):
            try:ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError,OSError):pass

def window_dpi(window):
    try:
        hwnd=ctypes.windll.user32.GetAncestor(window.winfo_id(),2)
        dpi=ctypes.windll.user32.GetDpiForWindow(hwnd)
        if dpi:return dpi
    except (AttributeError,OSError):pass
    return window.winfo_fpixels('1i')

def work_area(window):
    try:
        from ctypes.wintypes import RECT
        rect=RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48,0,ctypes.byref(rect),0):
            return rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top
    except (AttributeError,OSError):pass
    return 0,0,window.winfo_screenwidth(),window.winfo_screenheight()
