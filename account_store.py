"""Account-level credentials. Only digests are persisted on the host."""
import hashlib, json, secrets
from pathlib import Path

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

class Accounts:
    def __init__(self, path):
        self.path=Path(path)
        self.rows=json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {}
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        p=self.path.with_suffix('.tmp');p.write_text(json.dumps(self.rows,indent=2),encoding='utf-8');p.replace(self.path)
    def identify(self, token):
        if not isinstance(token,str) or not 20<=len(token)<=256:return None
        hashed=digest(token)
        return next((uid for uid,p in self.rows.items() if p.get('hash') and secrets.compare_digest(hashed,p['hash'])),None)
    def issue(self,uid,display):
        token=secrets.token_urlsafe(32)
        old=self.rows.get(uid,{})
        self.rows[uid]={'hash':digest(token),'display':display,'guilds':old.get('guilds',[])}
        self.save();return token
    def revoke(self,uid):
        self.rows.pop(uid,None);self.save()
