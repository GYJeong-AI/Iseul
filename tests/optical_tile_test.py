"""Check the bounded scratch-buffer API and reuse in the real layer compositor."""
import ctypes
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch
import cairo
import gi

for module,version in [('Gtk','4.0'),('Gdk','4.0'),('Adw','1')]:
    gi.require_version(module,version)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'build/desktop-widgets-next@local/studio'))
from optics_binding import native
from layers import Layers,blank,plate,apply_ink


def material(x=8,y=6,width=51,height=30,radius=8.25,blur=6,tint=.34):
    return (x,y,width,height,radius,1.25,.77,blur,tint,.74,1,1,2)


def rgba(surface):
    surface.flush()
    return bytes(surface.get_data())


class Tiles(unittest.TestCase):
    def test_invalid_and_large_extents_are_not_allocated(self):
        for w,h in [(1,0),(0,1),(-1,900),(16385,1),(16384,16384),(2048,512)]:
            self.assertEqual(native.dwn_tile_size(w,h),0)
        self.assertGreater(native.dwn_tile_size(100,90),100*90*12)

    def test_rejects_alias_short_or_unaligned_storage(self):
        image=ctypes.create_string_buffer(b'x'*30000)
        required=native.dwn_tile_size(51,30)
        tile=ctypes.create_string_buffer(required+2)
        for memory,capacity in [(tile,required-1),(ctypes.byref(tile,1),required),
                                (image,required),(ctypes.byref(image,32),required)]:
            self.assertEqual(native.dwn_render_cached(image,72,50,288,*material(),memory,capacity),0)
        self.assertEqual(image.raw,b'x'*30000+b'\0')
        self.assertFalse(any(tile.raw))

    def test_thumbnail_too_large_for_remaining_budget(self):
        image=blank(120,90,1)
        scene=Layers(image,1,None)
        scene.record(image,'todo',(8,6,51,30),1,None)
        initial=scene.bytes
        with patch('layers.MAX_LAYER_BYTES',initial):
            self.assertIsNotNone(scene.compose([(material(),None)]))
            self.assertEqual([None],scene.tiles)
            self.assertEqual(initial,scene.bytes)

    def test_overlap_text_and_changed_pixels(self):
        w,h=156,119
        bg=bytearray(random.Random(282).randbytes(w*h*4))
        source=cairo.ImageSurface.create_for_data(bg,cairo.FORMAT_ARGB32,w,h,w*4)
        scene=Layers(source,1,None)
        rects=[(8,6,96,69),(25,13,105,75),(6,91,142,24)]
        for idx,rect in enumerate(rects):
            pen=scene.record(source,'item'+str(idx),rect,1,None)
            pen.set_source_rgba(.16,.12,.98,.55)
            pen.rectangle(rect[0]+2.25,rect[1]+4.5,rect[2]-6.5,6)
            pen.fill()
            del pen
        initial=scene.bytes
        for i in range(20):
            points=[(material(*r,radius=(i+.5 if j!=1 else 8),blur=3,
                              tint=(.61 if i%3==0 and j==0 else .42)),None) for j,r in enumerate(rects)]
            actual,warning=scene.compose(points)
            data=bytearray(scene.base)
            normal=cairo.ImageSurface.create_for_data(data,cairo.FORMAT_ARGB32,w,h,w*4)
            for (values,_),(_,_,_,_,ink) in zip(points,scene.layers):
                self.assertTrue(plate(normal,values))
                self.assertTrue(apply_ink(normal,ink))
            self.assertEqual(rgba(actual),rgba(normal))
            self.assertIsNone(warning)
            self.assertTrue(all(scene.tiles))
            self.assertEqual(scene.bytes,initial+sum(map(len,scene.tiles)))
        self.assertLessEqual(scene.bytes,12*1024*1024)

    def test_unchanged_material_rechecks_exact_input(self):
        w,h=98,80
        n=native.dwn_tile_size(51,30)
        tile=bytearray(n)
        data=bytearray(random.Random(18).randbytes(w*h*4))
        for i in range(22):
            data[((10+i)*w+18)*4+i%3]^=127
            a,b=bytearray(data),bytearray(data)
            one=cairo.ImageSurface.create_for_data(a,cairo.FORMAT_ARGB32,w,h,w*4)
            two=cairo.ImageSurface.create_for_data(b,cairo.FORMAT_ARGB32,w,h,w*4)
            self.assertTrue(plate(one,material(),tile))
            self.assertTrue(plate(two,material()))
            self.assertEqual(rgba(one),rgba(two))


if __name__=='__main__':
    unittest.main()
