import unittest
from bridge import colors
from session_bridge import encode, scan


class BarTests(unittest.TestCase):
    def test_single_pixel_and_larger_bars(self):
        for pitch in (1, 2, 3):
            with self.subTest(pitch=pitch):
                palette=list(colors(encode('Barely','Hurt','',7)))
                def pixel(x,y):
                    i=(x-2)//pitch
                    return palette[i] if 2<=y<2+pitch and 0<=i<120 else (13,19,23)
                result,anchor=scan(pixel,512,128)
                self.assertIsNotNone(result)
                self.assertEqual(result['first'],'Barely')
                self.assertEqual(anchor.cols,120)

    def test_corrupt_bar_is_not_accepted(self):
        palette=list(colors(encode('Sushi','Banks','',1)))
        palette[60]=(255,255,255)
        def pixel(x,y):
            return palette[x-2] if y==2 and 2<=x<122 else (13,19,23)
        self.assertIsNone(scan(pixel,512,128)[0])
