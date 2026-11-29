"""Platform-neutral outbound state policy: only active lease renewals, and one clear."""
class Activity:
    def __init__(self, renew=30):
        self.renew=renew; self.sent=None; self.last=0; self.retry_at=0
    def due(self, current, now):
        if now < self.retry_at:return False
        if not current:return bool(self.sent)
        return current!=self.sent or now-self.last>=self.renew
    def accepted(self,current,now):
        self.sent=current or None;self.last=now;self.retry_at=0
    def failed(self,now):self.retry_at=now+15
