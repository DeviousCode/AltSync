import tempfile, unittest
from pathlib import Path
from game_install import install

SOURCE=Path(__file__).parent/'addon'/'AltSync'
class InstallRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.exe=self.root/'Forever'/'Forever.exe'
        self.addons=self.exe.parent/'Interface'/'AddOns'
        self.addons.mkdir(parents=True)
        self.exe.touch()
        self.target=self.addons/'AltSync'
    def tearDown(self):self.tmp.cleanup()
    def test_missing_bundle_no_writes(self):
        with self.assertRaisesRegex(ValueError,'Missing or unreadable bundled addon file'):
            install(self.exe,self.root/'missing')
        self.assertFalse(self.target.exists())
    def test_partial_bundle_no_writes(self):
        source=self.root/'partial';source.mkdir()
        (source/'AltSync.toc').write_bytes((SOURCE/'AltSync.toc').read_bytes())
        with self.assertRaises(ValueError):install(self.exe,source)
        self.assertFalse(self.target.exists())
    def test_install_and_repair(self):
        self.target.mkdir()
        (self.target/'AltSync.toc.new').touch()
        (self.target/'AltSync.lua.new').write_text('preserve nonempty file')
        (self.addons/'OtherAddon').mkdir()
        self.assertTrue(install(self.exe,SOURCE).samefile(self.target))
        for name in ('AltSync.toc','AltSync.lua'):
            self.assertEqual((self.target/name).read_bytes(),(SOURCE/name).read_bytes())
        self.assertFalse((self.target/'AltSync.toc.new').exists())
        self.assertTrue((self.target/'AltSync.lua.new').exists())
        self.assertTrue((self.addons/'OtherAddon').exists())
        self.assertFalse(list(self.target.glob('*.tmp')))
        self.assertTrue(install(self.exe,SOURCE).samefile(self.target))
    def test_bad_destination(self):
        self.target.mkdir();(self.target/'AltSync.lua').mkdir()
        with self.assertRaises(ValueError):install(self.exe,SOURCE)
        self.assertFalse((self.target/'AltSync.toc').exists())
    def test_marker_size_and_position_survive_each_install(self):
        for size in (1,2,3):
            install(self.exe,SOURCE,'CENTER',size)
            source=(self.target/'AltSync.lua').read_text()
            self.assertIn('local cellPixels='+str(size),source)
            self.assertIn('local markerPosition="CENTER"',source)
        before=(self.target/'AltSync.lua').read_bytes()
        for invalid in (0,4,True,1.5,'2',None):
            with self.assertRaises(ValueError):install(self.exe,SOURCE,'CENTER',invalid)
            self.assertEqual((self.target/'AltSync.lua').read_bytes(),before)
if __name__=='__main__':unittest.main()
