"""Two-endpoint compositor correctness, clipping and LCD channel masks."""
from pathlib import Path
import cairo
import ctypes
import random
import sys
import unittest
from array import array

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"build/desktop-widgets-next@local/studio"))
from optics_binding import native,apply_ink

def plane(w,h,values):
    return cairo.ImageSurface.create_for_data(array('I',values),cairo.FORMAT_ARGB32,w,h,w*4)

def pixels(s):
    s.flush()
    return array('I',bytes(s.get_data()))

class InkTests(unittest.TestCase):
    def test_lcd_coverage(self):
        target=plane(4,3,[0xff369cdb]*12)
        black=plane(2,1,[0xff000000,0xff007f44])
        white=plane(2,1,[0xffffffff,0xff0080ff])
        self.assertTrue(apply_ink(target,(1,1,black,white)))
        expected=[0xff369cdb]*12
        expected[6]=(0xff008000 | round(68+219*187/255))
        self.assertEqual(list(pixels(target)),expected)
        self.assertEqual(list(pixels(black)),[0xff000000,0xff007f44])
        self.assertEqual(list(pixels(white)),[0xffffffff,0xff0080ff])
    def test_interpolation(self):
        rng=random.Random(2508)
        base=[0xff000000|rng.getrandbits(24) for i in range(256)]
        masks=[]
        for alpha in range(256):
            low=0xff000000
            for k in [0,8,16]:
                low|=rng.randrange(alpha+1)<<k
            masks.append((low,low+(255-alpha)*0x10101))
        target=plane(16,16,base)
        self.assertTrue(apply_ink(target,(0,0,*(plane(16,16,end) for end in zip(*masks)))))
        for color,actual,(low,high) in zip(base,pixels(target),masks):
            self.assertEqual(actual>>24,255)
            for k in [0,8,16]:
                ch=lambda x:(x>>k)&255
                self.assertEqual(ch(actual),round(ch(low)+(ch(high)-ch(low))*ch(color)/255))
    def test_invalid_bounds_and_stride(self):
        buf=(ctypes.c_uint32*16)(*[0xff612334]*16)
        black=white=(ctypes.c_uint32*4)(*[0xffffffff]*4)
        args=[buf,4,4,16,2,2,black,white,2,2,8]
        for n,val in [(0,None),(1,0),(1,16385),(2,-1),(2,2**31-1),(3,8),(4,-1),
                      (4,3),(4,2**31-1),(5,3),(5,-1),(6,None),(7,None),(8,0),(9,3),(10,7)]:
            changed=args[:]
            changed[n]=val
            self.assertEqual(native.dwn_ink(*changed),0)
            self.assertEqual(list(buf),[0xff612334]*16)
        self.assertEqual(native.dwn_ink(*args),1)
        self.assertEqual([i for i,val in enumerate(buf) if val==0xffffffff],[10,11,14,15])
    def test_inconsistent_planes(self):
        with self.assertRaises(ValueError):
            apply_ink(plane(2,2,[0]*4),(0,0,plane(2,2,[0]*4),plane(1,1,[0])))

if __name__=='__main__':unittest.main()
