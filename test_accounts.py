import asyncio, ast, tempfile, types, unittest
from pathlib import Path
from account_store import Accounts,digest
from host_endpoint import validate_origin
from core import new_profile,desired,observe

class AccountTests(unittest.TestCase):
    def test_single_account_multiple_guilds(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'accounts.json';a=Accounts(path);token=a.issue('111','Example');a.rows['111']['guilds']=['10','20'];a.save()
            self.assertNotIn(token,path.read_text());self.assertEqual(Accounts(path).identify(token),'111')
            new=a.issue('111','Example');self.assertIsNone(a.identify(token));self.assertEqual(a.rows['111']['guilds'],['10','20']);self.assertEqual(a.identify(new),'111');a.revoke('111');self.assertIsNone(a.identify(new))
    def test_origin_validation(self):
        for url in ['https://sync.example.org','http://127.0.0.1:8765']:
            self.assertEqual(validate_origin(url),url)
        for url in ['http://example.org','https://user:secret@example.org','https://example.org/path','https://example.org?token=x']:
            with self.assertRaises(ValueError):validate_origin(url)

class StateTests(unittest.IsolatedAsyncioTestCase):
    async def test_clear_restores_each_enabled_server(self):
        nodes=ast.parse(Path('bot.py').read_text()).body
        state=next(n for n in nodes if isinstance(n,ast.AsyncFunctionDef) and n.name=='state')
        p={f'{g}:111':new_profile('Original') for g in ['10','20','30']}
        for v in p.values():v.update(character='Active Character',source='live',generated='Original (Active)',owns_nick=True)
        calls=[];heartbeats={k:1 for k in p};nick={k:v['generated'] for k,v in p.items()};nick['20:111']='Manual edit'
        async def apply_profile(k,v):
            calls.append(k);observe(v,nick[k],True);nick[k]=desired(v,nick[k],'Display',True);return 'Nickname restored'
        ns=dict(lock=asyncio.Lock(),account_id=lambda r:'111',accounts=types.SimpleNamespace(rows={'111':{'guilds':['10','20']}}),APPROVED_IDS={10,20,30},profiles=p,heartbeats=heartbeats,next_retry={},time=__import__('time'),save=lambda:None,apply_profile=apply_profile,web=types.SimpleNamespace(json_response=lambda d,**kw:d))
        exec(compile(ast.Module(body=[state],type_ignores=[]),'bot.py','exec'),ns)
        class Request:
            async def json(self):return {'character':'','realm':''}
        await ns['state'](Request());self.assertEqual(calls,['10:111','20:111']);self.assertEqual(nick['10:111'],'Original');self.assertEqual(nick['20:111'],'Manual edit');self.assertEqual(nick['30:111'],'Original (Active)');self.assertNotIn('10:111',heartbeats)
