import unittest
from window_display import Display


class DisplayTests(unittest.TestCase):
    def test_left_monitor_and_taskbar(self):
        monitor=Display(-1920,40,0,1080,1)
        self.assertEqual(monitor.fit(100,1000,800,600),(-800,480,800,600))

    def test_oversized_window_fits_small_display(self):
        self.assertEqual(Display(100,200,900,800,1).fit(-500,-500,1600,1200),
                         (100,200,800,600))

    def test_valid_position_stays_put(self):
        self.assertEqual(Display(0,0,3840,2120,2).fit(200,300,1080,780),
                         (200,300,1080,780))
