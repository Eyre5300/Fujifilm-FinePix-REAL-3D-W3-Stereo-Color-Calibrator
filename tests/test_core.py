import os,struct,unittest
from pathlib import Path
import numpy as np
from w3cal.calibration import apply,BAYER,calibrate
from w3cal.photos import homography,project,sample,auto_corners
from w3cal.container import parse_sections
from w3cal.firmware import build,SOURCE_HASH

class CalibrationTests(unittest.TestCase):
    def test_independent_scalar_interpolation(self):
        rng=np.random.default_rng(614)
        for size in (8,16):
            step=256//size;table=rng.integers(-120,121,(size,size,size,3),dtype='int8')
            pixels=rng.integers(0,256,(17,19,4),dtype='uint8');out=apply(pixels,table)
            for y,x in np.ndindex(17,19):
                a,b,u,v=map(int,pixels[y,x]);coord=[(a+b+1)//2,u,v];node=[i//step for i in coord];f=[i%step if n<size-1 else 0 for i,n in zip(coord,node)]
                axes=sorted(range(3),key=lambda i:-f[i]);fs=[f[i] for i in axes];weights=[step-fs[0],fs[0]-fs[1],fs[1]-fs[2],fs[2]]
                raw=np.zeros(3,dtype='int64')
                for i,w in enumerate(weights):
                    if i and node[axes[i-1]]<size-1:node[axes[i-1]]+=1
                    raw+=w*table[tuple(node)].astype('int64')
                if a+b in (0,510):raw[:]=0
                phase=int(BAYER[((17-y)&3)*4+((19-x)&3)])
                dy,du,dv=np.floor_divide(raw+phase*(step//2),step*8)
                self.assertTrue(np.array_equal(out[y,x],np.clip([a+dy,b+dy,u+du,v+dv],0,255)))
    def test_zero_identity_and_extremes(self):
        rng=np.random.default_rng(4);p=rng.integers(0,256,(35,7,4),dtype='uint8')
        p[0]=[0,0,128,128];p[1]=[255,255,128,128]
        for size in (8,16):self.assertTrue(np.array_equal(apply(p,np.zeros((size,size,size,3),'int8')),p))
    def test_bad_geometry_and_empty_inputs(self):
        with self.assertRaises(ValueError):homography([[0,0],[100,0],[100,100],[0,100]])
        with self.assertRaises(ValueError):calibrate([])
        with self.assertRaises(ValueError):calibrate([],1500)
        self.assertIsNone(auto_corners(np.full((240,360,3),128,'uint8')))
    def test_wrong_firmware_rejected(self):
        with self.assertRaises(ValueError):build(b'not official',bytes(12288))
        with self.assertRaises(ValueError):parse_sections(b'bad')
    def test_projective_patch_order(self):
        rgb=np.zeros((520,760,3),'uint8')
        for i in range(24):rgb[(i//6)*120+20:(i//6)*120+100,(i%6)*120+20:(i%6)*120+100]=[i*8+10,i*7+20,i*6+30]
        corners=[[60,60],[660,60],[60,420],[660,420]];rows=sample(rgb,corners)
        self.assertEqual(len(rows),24);self.assertEqual(rows[23]['median'],[194,181,168])

class NativeIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('W3_OFFICIAL_FIRMWARE'),'supply W3_OFFICIAL_FIRMWARE to test the native firmware')
    def test_exact_generated_container(self):
        from w3cal.verification import verify
        import hashlib
        source=Path(os.environ['W3_OFFICIAL_FIRMWARE']).read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(),SOURCE_HASH)
        rng=np.random.default_rng(42);right=rng.integers(-32,33,(16,16,16,3),dtype='int8');left=rng.integers(-24,25,(8,8,8,3),dtype='int8')
        for lt in (None,left):
            data,edits,parts=build(source,right.tobytes(),None if lt is None else lt.tobytes(),0x23)
            self.assertEqual(len(data),len(source));self.assertEqual(struct.unpack_from('<I',data,0x208)[0],0x23)
            self.assertTrue(verify(data,parts,right,lt)['passed'])
        damaged=bytearray(source);damaged[-1]^=1
        with self.assertRaises(ValueError):build(bytes(damaged),right.tobytes())
        with self.assertRaises(ValueError):build(source,right.tobytes(),minor=0x2a)

if __name__=='__main__':unittest.main()
