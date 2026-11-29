import io
import json
import unittest
import urllib.error
from unittest.mock import patch, MagicMock
from backend_session import BackendSession, SupersededSession


class BackendTests(unittest.TestCase):
    def health(self, hosted):
        response=MagicMock();response.__enter__.return_value=io.BytesIO(json.dumps({'session_protocol':1} if hosted else {}).encode())
        opener=MagicMock();opener.open.return_value=response
        return patch('urllib.request.build_opener',return_value=opener)

    def test_local_contract_is_unchanged(self):
        calls=[]
        def post(path,data,token):calls.append((path,data));return {'result':'ok'}
        with self.health(False):BackendSession('http://127.0.0.1:8765',post).send(('Sushi Banks',''), 'token')
        self.assertEqual(calls,[('/state',{'character':'Sushi Banks','realm':''})])

    def test_health_request_identifies_application(self):
        post=MagicMock(return_value={'result':'ok'})
        with self.health(False) as factory:
            BackendSession('https://example.org',post).send(('Sushi',''),'token')
            request=factory.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header('User-agent'),'SushiCode-AltSync/0.8')

    def test_hosted_sequence_and_shutdown(self):
        calls=[]
        def post(path,data,token):
            calls.append((path,data.copy()))
            return {'session':'session'} if path=='/session' else {'result':'ok'}
        with self.health(True):
            backend=BackendSession('https://example.org',post)
            backend.send(('Sushi Banks',''),'token');backend.send(None,'token')
        self.assertEqual([c[0] for c in calls],['/session','/state','/state'])
        self.assertEqual(calls[-1][1],dict(character='',realm='',session='session',sequence=2))

    def test_idle_exit_does_not_replace_newer_session(self):
        post=MagicMock()
        with self.health(True):BackendSession('https://example.org',post).send(None,'token')
        post.assert_not_called()

    def test_stale_session_does_not_automatically_reacquire(self):
        calls=[]
        def post(path,data,token):
            calls.append(path)
            if path=='/session':return {'session':'old'}
            raise urllib.error.HTTPError('https://example.org',409,'Conflict',{},io.BytesIO(b'{"error":"Stale session or request"}'))
        with self.health(True):
            backend=BackendSession('https://example.org',post)
            self.assertRaises(SupersededSession,backend.send,('Sushi',''),'token')
        self.assertEqual(calls,['/session','/state'])
