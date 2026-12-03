import unittest
from unittest.mock import Mock
from capture_windows import Windows
from session_bridge import scan,Anchor,encode
from bridge import colors
from PIL import Image
from positions import POSITIONS, capture_offset
class CaptureRepairTests(unittest.TestCase):
    def test_live_client_geometry_with_borders_resize_and_ultrawide(self):
        win=Windows.__new__(Windows)
        win.u=Mock()
        win.u.IsWindow.return_value=True
        win.u.IsWindowVisible.return_value=True
        win.u.IsIconic.return_value=False
        win.owns_point=Mock(return_value=True)
        for width,height,left,top in ((1920,1080,0,0),(3440,1440,108,131),
                                      (5120,1440,-5000,57),(3840,2160,8,31),
                                      (1280,720,508,231)):
            def client(hwnd,rect):
                rect._obj.right=width;rect._obj.bottom=height;return True
            def origin(hwnd,point):
                point._obj.x=left;point._obj.y=top;return True
            win.u.GetClientRect.side_effect=client
            win.u.ClientToScreen.side_effect=origin
            for position in POSITIONS.values():
                with self.subTest(size=(width,height),origin=(left,top),position=position):
                    ox,oy,w,h=capture_offset(width,height,position)
                    self.assertEqual(win.region(123,position),
                                     dict(left=left+ox,top=top+oy,width=w,height=h))

    def test_scaled_header(self):
        im=Image.new('RGB',(512,128),(13,19,23))
        for i,c in enumerate(colors(encode('Grave','Error','Realm',9))):
            for x in range(4):
                for y in range(4):im.putpixel((8+i*4+x,8+y),c)
        found,_=scan(lambda x,y:im.getpixel((x,y)),*im.size)
        self.assertEqual((found['first'],found['last']),('Grave','Error'))
    def test_ownership(self):
        win=Windows.__new__(Windows);win.owns_point=Mock(return_value=True)
        a=Anchor(10,10,1,120);reg={'left':-1920,'top':0}
        self.assertTrue(win.owns_bridge(123,reg,a));self.assertEqual(win.owns_point.call_count,120)
        win.owns_point.side_effect=lambda hwnd,x,y: x<-1880
        self.assertFalse(win.owns_bridge(123,reg,a))
if __name__=='__main__':unittest.main()
