import asyncio,ast,types,unittest,time,tempfile
from pathlib import Path
from activity import Activity
from game_install import candidates,install
from core import new_profile,desired,observe

class ActivityTests(unittest.TestCase):
    def test_idle_sends_nothing(self):
        a=Activity();self.assertFalse(any(a.due(None,t) for t in range(0,3600)))
    def test_lease_only_while_valid(self):
        a=Activity();v=('Valeria','Realm');self.assertTrue(a.due(v,0));a.accepted(v,0);self.assertFalse(a.due(v,29));self.assertTrue(a.due(v,30));self.assertTrue(a.due(('Ironbeard','Realm'),2))
    def test_logout_once(self):
        a=Activity();a.accepted(('Valeria','Realm'),0);self.assertTrue(a.due(None,1));a.accepted(None,1);self.assertFalse(a.due(None,3600))
    def test_backoff(self):
        a=Activity();a.failed(0);self.assertFalse(a.due(('Valeria','Realm'),14));self.assertTrue(a.due(('Valeria','Realm'),15))
    def test_install_only_own_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/'WowForever.exe';exe.touch();addons=root/'Interface'/'AddOns';addons.mkdir(parents=True);(addons/'other.txt').write_text('safe')
            self.assertEqual(candidates(root),[exe.resolve()]);target=install(exe,Path('addon/AltSync'));self.assertTrue((target/'AltSync.lua').exists());self.assertEqual((addons/'other.txt').read_text(),'safe')
    def test_no_invalid_install(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'notwow.exe';exe.touch();self.assertRaises(ValueError,install,exe,Path('addon/AltSync'))

class VoiceHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Execute the actual event handler with stubbed transport and Discord member.
        node=next(n for n in ast.parse(Path('bot.py').read_text()).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='on_voice_state_update');node.decorator_list=[]
        self.p=new_profile('Sushi');self.p.update(source='live',character='Valeria',generated='Sushi (Valeria)',owns_nick=True)
        self.m=types.SimpleNamespace(guild=types.SimpleNamespace(id=1),id=2,nick='Sushi (Valeria)')
        self.calls=[];self.heartbeats={'1:2':time.monotonic()}
        async def apply(m,p,transition=None):
            self.calls.append(transition);observe(p,m.nick,transition);m.nick=desired(p,m.nick,'Sushi',transition);p['owns_nick']=False;return 'Nickname: '+m.nick
        ns=dict(APPROVED_IDS={1},lock=asyncio.Lock(),profiles={'1:2':self.p},key=lambda m:'1:2',heartbeats=self.heartbeats,retry_count={},save=lambda:None,apply=apply,log=types.SimpleNamespace(info=lambda *a:None))
        exec(compile(ast.Module(body=[node],type_ignores=[]),'bot.py','exec'),ns);self.handler=ns['on_voice_state_update']
    async def test_leave_without_companion(self):
        await self.handler(self.m,types.SimpleNamespace(channel=1),types.SimpleNamespace(channel=None));self.assertEqual(self.m.nick,'Sushi');self.assertEqual(self.p['character'],'');self.assertFalse(self.heartbeats);self.assertEqual(self.calls,[False])
        await self.handler(self.m,types.SimpleNamespace(channel=None),types.SimpleNamespace(channel=1));self.assertEqual(self.calls,[False]);self.assertEqual(self.m.nick,'Sushi')
    async def test_manual_edit_preserved_on_leave(self):
        self.m.nick='Moo Moo';await self.handler(self.m,types.SimpleNamespace(channel=1),types.SimpleNamespace(channel=None));self.assertEqual(self.m.nick,'Moo Moo');self.assertEqual(self.p['baseline'],'Moo Moo')
    async def test_move_channels_no_change(self):
        await self.handler(self.m,types.SimpleNamespace(channel=1),types.SimpleNamespace(channel=2));self.assertEqual(self.calls,[])
if __name__=='__main__':unittest.main()
