import random
import unittest
from mss.screenshot import ScreenShot
from bridge import colors
from session_bridge import encode,scan,scan_frame,HEADER,TOL


class FrameScanTests(unittest.TestCase):
    def frame(self,x,y,pitch=1,tolerance=0):
        w,h=512,128
        pixels=bytearray(bytes((23,19,13,255))*(w*h))
        for i,rgb in enumerate(colors(encode('Synthetic','Character','Realm',7))):
            rgb=tuple(max(0,min(255,c+(tolerance if c<128 else -tolerance))) for c in rgb)
            for yy in range(y,min(h,y+pitch)):
                for xx in range(x+i*pitch,min(w,x+(i+1)*pitch)):
                    at=(yy*w+xx)*4;pixels[at:at+4]=bytes((*rgb[::-1],255))
        return ScreenShot(pixels,{'left':0,'top':0,'width':w,'height':h})

    def test_all_edges_and_color_tolerance_match_generic_decoder(self):
        for x,y,pitch in [(0,0,1),(392,127,1),(196,63,1),(2,2,2),(2,2,3)]:
            for tolerance in (0,TOL):
                with self.subTest(x=x,y=y,pitch=pitch,tolerance=tolerance):
                    image=self.frame(x,y,pitch,tolerance)
                    expected=scan(image.pixel,image.width,image.height)
                    found=scan_frame(image)
                    self.assertIsNotNone(expected[0]);self.assertEqual(found,expected)

    def test_row_edge_does_not_merge_header_runs(self):
        image=self.frame(0,5)
        # A matching pixel at the preceding row's right edge must not hide x=0.
        r,g,b=HEADER[0];at=(4*512+511)*4
        image.raw[at:at+4]=bytes((b,g,r,255))
        self.assertIsNotNone(scan_frame(image)[0])

    def test_random_noise_and_invalid_checksum_not_accepted(self):
        rng=random.Random(61)
        image=ScreenShot(bytearray(rng.randbytes(512*128*4)),
                         {'left':0,'top':0,'width':512,'height':128})
        self.assertEqual(scan_frame(image)[0],scan(image.pixel,512,128)[0])
        image=self.frame(2,2);at=(2*512+62)*4
        image.raw[at:at+4]=bytes((255,255,255,255))
        self.assertIsNone(scan_frame(image)[0])

    def test_cached_anchor_and_disabled_search(self):
        image=self.frame(3,3)
        found,anchor=scan_frame(image)
        self.assertEqual(scan_frame(image,anchor,False)[0],found)
        self.assertIsNone(scan_frame(image,search=False)[0])
