import tempfile
import unittest
from pathlib import Path
from positions import POSITIONS, capture_offset, discover
from game_install import install
from session_bridge import encode, scan
from bridge import colors


class PositionTests(unittest.TestCase):
    def test_discovery_finds_unexpected_position_and_stops(self):
        from types import SimpleNamespace
        palette=list(colors(encode('Sushi','Banks','',1)))
        choices=list(POSITIONS.values())
        visited=[]
        class Window:
            def region(self,hwnd,position):
                return dict(left=choices.index(position)*512,top=0,width=512,height=128)
            def owns_bridge(self,*args):return True
        def grab(region):
            index=region['left']//512;visited.append(index)
            def pixel(x,y):
                return palette[x-2] if choices[index]=='RIGHT' and y==2 and 2<=x<122 else (13,19,23)
            return SimpleNamespace(pixel=pixel,width=512,height=128)
        frame,anchor,position,count,_,_=discover(Window(),1,grab)
        self.assertEqual(position,'RIGHT')
        self.assertEqual(frame['first'],'Sushi')
        self.assertEqual(count,6)
        self.assertEqual(len(visited),6)

    def test_all_nine_positions_decode_in_bounded_region(self):
        palette=list(colors(encode('Sushi','Banks','',1)))
        for position in POSITIONS.values():
            with self.subTest(position=position):
                ox,oy,w,h=capture_offset(1920,1080,position)
                x=2 if 'LEFT' in position else 1920-122 if 'RIGHT' in position else 900
                y=2 if 'TOP' in position else 1077 if 'BOTTOM' in position else 539
                x-=ox;y-=oy
                self.assertTrue(0<=x<=w-120 and 0<=y<h)
                def pixel(px,py):
                    return palette[px-x] if py==y and x<=px<x+120 else (13,19,23)
                frame,anchor=scan(pixel,w,h)
                self.assertIsNotNone(frame)
                self.assertEqual(frame['first'],'Sushi')
                self.assertEqual(anchor.cols,120)

    def test_installer_position_and_other_addons_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/'Wow.exe';exe.touch()
            (root/'Interface'/'AddOns').mkdir(parents=True)
            for position in POSITIONS.values():
                folder=install(exe,'addon/AltSync',position)
                self.assertIn('local markerPosition="'+position+'"',(folder/'AltSync.lua').read_text())
            self.assertRaises(ValueError,install,exe,'addon/AltSync','INVALID')

    def test_larger_markers_fit_and_decode_at_every_position(self):
        palette=list(colors(encode('Holy','Countenance','Realm',9)))
        for width,height in ((1920,1080),(3440,1440),(5120,1440)):
            for size in (2,3):
                for position in POSITIONS.values():
                    with self.subTest(resolution=(width,height),size=size,position=position):
                        ox,oy,w,h=capture_offset(width,height,position)
                        x=2 if 'LEFT' in position else width-120*size-2 if 'RIGHT' in position else (width-120*size)//2
                        y=2 if 'TOP' in position else height-size-2 if 'BOTTOM' in position else (height-size)//2
                        x-=ox;y-=oy
                        self.assertTrue(0<=x and x+120*size<=w and 0<=y and y+size<=h)
                        def pixel(px,py):
                            index=(px-x)//size
                            return palette[index] if y<=py<y+size and 0<=index<120 else (13,19,23)
                        frame,_=scan(pixel,w,h)
                        self.assertEqual(frame['first'],'Holy')

    def test_scaled_large_marker_needs_wide_capture_fallback(self):
        from types import SimpleNamespace
        palette=list(colors(encode('Holy','Countenance','Realm',9)))
        for position in ('TOP','TOPRIGHT','CENTER'):
            with self.subTest(position=position):
                width,height=3440,1440
                # A nominal 360px marker at 2x game scaling is 720px wide.
                size=6
                x=width-120*size-2 if position=='TOPRIGHT' else (width-120*size)//2
                y=2 if position.startswith('TOP') else (height-size)//2
                class Window:
                    capture_width=512
                    def region(self,hwnd,pos):
                        ox,oy,w,h=capture_offset(width,height,pos,self.capture_width)
                        return dict(left=ox,top=oy,width=w,height=h)
                    def owns_bridge(self,*args):return True
                def grab(region):
                    def pixel(px,py):
                        sx,sy=px+region['left'],py+region['top']
                        i=(sx-x)//size
                        return palette[i] if y<=sy<y+size and 0<=i<120 else (13,19,23)
                    return SimpleNamespace(pixel=pixel,width=region['width'],height=region['height'])
                win=Window()
                frame,_,found,_,_,_=discover(win,1,grab,position)
                self.assertIsNotNone(frame)
                self.assertEqual(frame['first'],'Holy')
                self.assertEqual(found,position)
                self.assertEqual(win.capture_width,512)
