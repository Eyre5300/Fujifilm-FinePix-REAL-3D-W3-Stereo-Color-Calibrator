"""Synthetic two-light regression with known per-eye response; no private photos."""
import hashlib,unittest
import numpy as np
from w3cal.photos import linear,encoded
from w3cal.calibration import calibrate

def shots():
    colours=np.array([[115,82,68],[194,150,130],[98,122,157],[87,108,67],[133,128,177],[103,189,170],
      [214,126,44],[80,91,166],[193,90,99],[94,60,108],[157,188,64],[224,163,46],
      [56,61,150],[70,148,73],[175,54,60],[225,199,50],[187,86,149],[58,143,170],
      [220,220,220],[185,185,185],[150,150,150],[115,115,115],[80,80,80],[45,45,45]],float)
    out=[]
    for index,light in enumerate(([1.03,1,.97],[.98,1,1.02])):
        images=[];packed=[]
        for eye,gain in enumerate(([1,1,1],[.94,1.03,.96])):
            c=encoded(np.clip(linear(colours)*light*gain,0,1)).round().astype('uint8')
            im=np.zeros((520,760,3),'uint8')+25
            for i in range(24):im[(i//6)*120+20:(i//6)*120+100,(i%6)*120+20:(i%6)*120+100]=c[i]
            from PIL import Image
            yc=np.asarray(Image.fromarray(im).convert('YCbCr'));p=np.empty((520,380,4),'uint8')
            p[:,:,0]=yc[:,::2,0];p[:,:,1]=yc[:,1::2,0];p[:,:,2:]=(yc[:,::2,1:].astype('uint16')+yc[:,1::2,1:]+1)//2
            images.append(im);packed.append(p)
        out.append(dict(name=f'synthetic-{index}',path='',sha256=hashlib.sha256(images[0].tobytes()).hexdigest(),
            images=images,packed=packed,jpeg=[dict(quality=96,subsampling=1)]*2,metadata=[{}]*2,
            corners=[[[60,60],[660,60],[60,420],[660,420]]]*2))
    return out

class MultipleLightTests(unittest.TestCase):
    def test_two_lights_and_default_left_identity(self):
        s=shots();r=calibrate(s)
        self.assertIsNone(r['left']);self.assertTrue(r['report']['passed'],r['report']['blocked'])
        for original,preview in zip(s,r['previews']):self.assertTrue(np.array_equal(original['images'][0],preview[1]))
        for v in r['report']['validation']:self.assertLess(v['after']['chroma_rmse'],v['before']['chroma_rmse'])
    def test_duplicate_rejected(self):
        s=shots()[0]
        with self.assertRaises(ValueError):calibrate([s,s])
