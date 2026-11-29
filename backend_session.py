"""Negotiate hosted session fencing while preserving the local v0.7 API."""
import json
import urllib.request
import urllib.error


class SupersededSession(RuntimeError):
    pass


class BackendSession:
    def __init__(self, origin, post):
        self.origin = origin
        self.post = post
        self.token = None
        self.hosted = None
        self.session = None
        self.sequence = 0

    def send(self, value, token):
        if token != self.token:
            self.token = token
            self.hosted = None
            self.session = None
            self.sequence = 0
        if self.hosted is None:
            request=urllib.request.Request(self.origin+'/health',headers={'User-Agent':'SushiCode-AltSync/0.8'})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=8) as response:
                self.hosted = json.load(response).get('session_protocol') == 1
        payload = {'character': value[0] if value else '', 'realm': value[1] if value else ''}
        if self.hosted:
            if self.session is None:
                if not value:
                    return {'result': 'No hosted session to restore'}
                self.session = self.post('/session', {}, token)['session']
            self.sequence += 1
            payload.update(session=self.session, sequence=self.sequence)
        try:
            return self.post('/state', payload, token)
        except urllib.error.HTTPError as error:
            if self.hosted and error.code == 409:
                # A competing/newer session must never be replaced automatically.
                detail = error.read(4096).decode('utf-8', errors='replace')
                if 'Stale session' in detail:
                    error.close()
                    raise SupersededSession('A newer companion session is active. Reconnect explicitly.') from error
            raise
