"""User-visible regressions: true split colours and an always reachable action."""
import sys,time,unittest,itertools,re
import numpy as np
from w3cal.comparison import measured_comparison,draw_canvas,hex_colour
from w3cal.photos import NAMES
from test_multilight import shots

class ComparisonTests(unittest.TestCase):
    def test_original_and_predicted_eyes_are_not_swapped(self):
        s=shots()[0];rgb=[(80,95,110),(90,105,120),(100,115,130),(110,125,140)]
        images=[np.full_like(s['images'][0],c) for c in rgb]
        result=measured_comparison(images,s['corners'],[1,2])
        self.assertEqual(len(result),24)
        for row in result:
            self.assertEqual(row['before'],[list(rgb[0]),list(rgb[2])])
            self.assertEqual(row['after'],[list(rgb[1]),list(rgb[3])])
            self.assertEqual(row['accepted'],row['index'] in (1,2))

@unittest.skipUnless(sys.platform=='win32','native Windows DPI and widget layout')
class LayoutTests(unittest.TestCase):
    def settle(self,a):
        for _ in range(4):a.update();a.redraw();a.update();time.sleep(.03)
    def test_primary_action_at_small_and_large_windows_and_dpi(self):
        from w3cal.app import App,LIGHTS
        patches=[dict(index=i+1,name=NAMES[i],accepted=i<21,before=[[80,95,110],[100,115,130]],after=[[80,95,110],[81,95,111]]) for i in range(24)]
        shot=shots()[0]
        val=dict(file=shot['name'],radius=.24,valid_patches=list(range(1,22)),before=dict(chroma_rmse=.05,brightness_ev_rmse=.2),after=dict(chroma_rmse=.01,brightness_ev_rmse=.03))
        for scale,language in itertools.product((1,1.25,1.5,2),('zh','en')):
            a=App(ui_scale=scale,language=language)
            try:
                self.assertEqual(a.kelvin.get(),a.t(LIGHTS[0]));self.assertFalse(hasattr(a,'camera'));self.assertFalse(hasattr(a,'stock'));self.assertFalse(hasattr(a,'confirm'))
                a.added([shot]);self.assertEqual(str(a.primary['state']),'normal')
                a.result=dict(comparisons=[patches],report=dict(passed=True,validation=[val]))
                for w,h in ((760,560),(1120,800)):
                    a.geometry(f'{round(w*scale)}x{round(h*scale)}')
                    for stage in range(3):
                        with self.subTest(scale=scale,width=w,stage=stage,language=language):
                            a.show_stage(stage);self.settle(a)
                            self.assertTrue(a.primary.winfo_ismapped())
                            x=a.primary.winfo_rootx()-a.winfo_rootx();y=a.primary.winfo_rooty()-a.winfo_rooty()
                            self.assertGreaterEqual(x,0);self.assertGreaterEqual(y,0)
                            self.assertLessEqual(x+a.primary.winfo_width(),a.winfo_width())
                            self.assertLessEqual(y+a.primary.winfo_height(),a.winfo_height())
                            self.assertLessEqual(a.body.winfo_y()+a.body.winfo_height(),a.footer.winfo_y())
                            if stage==0:self.assertGreater(a.canvas.winfo_height(),100*scale)
                            if stage==1:
                                c=a.preview_canvas;self.assertGreater(c.winfo_height(),100*scale)
                                for i in range(1,25):
                                    before=[]
                                    for kind in ('before','after'):
                                        left=c.find_withtag(f'patch-{i}-{kind}-0')[0];right=c.find_withtag(f'patch-{i}-{kind}-1')[0]
                                        l=c.coords(left);r=c.coords(right);self.assertEqual(l[2],r[0]);self.assertEqual(l[1],r[1]);self.assertEqual(l[3],r[3]);self.assertGreater(l[3],l[1])
                                        self.assertEqual(c.itemcget(left,'fill'),hex_colour(patches[i-1][kind][0]))
                                        self.assertEqual(c.itemcget(right,'fill'),hex_colour(patches[i-1][kind][1]))
                                        before.append(l)
                                    self.assertLess(before[0][3],before[1][1])
                                    label=c.find_withtag(f'patch-label-{i}')[0]
                                    self.assertLessEqual(c.bbox(label)[3],before[0][1])
                                    if language=='en':self.assertIsNone(re.search('[\u3400-\u9fff]',c.itemcget(label,'text')))
                a.busy=True;a.sync();self.assertEqual(str(a.primary['state']),'disabled')
            finally:a.destroy()
