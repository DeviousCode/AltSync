import tempfile
import time
import unittest
from pathlib import Path
from handshake import Handshake, FileWake


class HandshakeTests(unittest.TestCase):
    def test_capture_stops_but_identity_survives(self):
        h = Handshake()
        h.begin(10)
        self.assertTrue(h.scanning(11))
        h.confirm(('Sushi Banks', 'Realm'), 12)
        self.assertFalse(h.scanning(13))
        self.assertEqual(h.value, ('Sushi Banks', 'Realm'))
        self.assertFalse(h.scanning(10000))

    def test_switch_invalidates_and_loading_has_bounded_window(self):
        h = Handshake()
        h.confirm(('Old', 'Realm'), 1)
        self.assertTrue(h.changed(5))
        self.assertIsNone(h.value)
        self.assertTrue(h.scanning(124))
        self.assertFalse(h.scanning(125))

    def test_writes_during_loading_do_not_restart_deadline(self):
        h = Handshake()
        h.begin(1)
        self.assertFalse(h.changed(60))
        self.assertEqual(h.deadline, 121)

    @unittest.skipUnless(__import__('os').name == 'nt', 'Windows notification API')
    def test_real_directory_notification(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'WTF' / 'Account').mkdir(parents=True)
            watcher = FileWake(root / 'Wow.exe')
            try:
                self.assertFalse(watcher.changed())
                (root / 'WTF' / 'Account' / 'test.txt').write_text('reload')
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    if watcher.changed():
                        break
                    time.sleep(.01)
                else:
                    self.fail('No recursive file notification received')
                self.assertFalse(watcher.changed())
            finally:
                watcher.close()


if __name__ == '__main__':
    unittest.main()
