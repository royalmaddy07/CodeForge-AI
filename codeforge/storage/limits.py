"""Persistent atomic quotas shared across sessions and worker processes."""
import time
from codeforge.config import TutorError
from codeforge.storage.conversations import ConversationStore

class UsageLimiter(ConversationStore):
    def __init__(self, path):
        super().__init__(path)
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS usage (principal TEXT, action TEXT, bucket INTEGER, count INTEGER NOT NULL, PRIMARY KEY(principal,action,bucket))")

    def consume(self, principal, action, per_minute=10, per_day=100, global_daily=500, now=None):
        now = time.time() if now is None else now
        minute, day = int(now//60), int(now//86400)
        rules = [(principal,action+":minute",minute,per_minute), (principal,action+":day",day,per_day), ("*",action+":global",day,global_daily)]
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for owner,key,bucket,maximum in rules:
                row = conn.execute("SELECT count FROM usage WHERE principal=? AND action=? AND bucket=?",(owner,key,bucket)).fetchone()
                if row and row[0] >= maximum:
                    raise TutorError("Usage limit reached. Wait for the next window or contact the administrator.")
            for owner,key,bucket,_ in rules:
                conn.execute("INSERT INTO usage VALUES(?,?,?,1) ON CONFLICT(principal,action,bucket) DO UPDATE SET count=count+1",(owner,key,bucket))
            # Counters older than two days cannot participate in an active window.
            conn.execute("DELETE FROM usage WHERE (action LIKE '%:minute' AND bucket<?) OR (action NOT LIKE '%:minute' AND bucket<?)",(minute-2880,day-2))
