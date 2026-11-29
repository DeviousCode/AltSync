import unittest
from unittest.mock import Mock
from capture_windows import Windows
from session_bridge import scan,Anchor,encode
from bridge import colors
from PIL import Image
class CaptureRepairTests(unittest.TestCase):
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
