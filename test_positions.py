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
