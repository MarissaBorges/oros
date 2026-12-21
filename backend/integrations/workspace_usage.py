"""Conservative persistent Workspace admission; never enrolls projects in billing."""
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from backend.integrations.google_workspace import GoogleWorkspaceError


class WorkspaceUsage:
    def __init__(self, db, project, *, standard_tier=False):
        self.db, self.project, self.standard_tier = db, project, standard_tier
        with db.transaction() as c:
            c.execute('CREATE TABLE IF NOT EXISTS workspace_usage (project TEXT, bucket TEXT, count INTEGER NOT NULL, PRIMARY KEY(project,bucket))')
            c.execute('CREATE TABLE IF NOT EXISTS workspace_backoff (project TEXT PRIMARY KEY, until REAL NOT NULL)')

    def reserve(self, endpoint):
        if not self.standard_tier:
            raise GoogleWorkspaceError('standard_tier_not_confirmed')
        now=time.time()
        periods=[(f'minute:{int(now//60)}',30),(f'day:{int(now//86400)}',1000)]
        with self.db.transaction() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT until FROM workspace_backoff WHERE project=?',(self.project,)).fetchone()
            if row and row[0]>now: raise GoogleWorkspaceError('rate_limited')
            for bucket,limit in periods:
                row=c.execute('SELECT count FROM workspace_usage WHERE project=? AND bucket=?',(self.project,bucket)).fetchone()
                if row and row[0]>=limit: raise GoogleWorkspaceError('rate_limited')
            for bucket,_ in periods:
                c.execute('INSERT INTO workspace_usage VALUES (?,?,1) ON CONFLICT(project,bucket) DO UPDATE SET count=count+1',(self.project,bucket))
            c.execute('INSERT INTO workspace_usage VALUES (?,?,1) ON CONFLICT(project,bucket) DO UPDATE SET count=count+1',(self.project,'endpoint:'+endpoint))

    def cooldown(self, value):
        try: delay=float(value)
        except (TypeError,ValueError):
            try: delay=parsedate_to_datetime(value).timestamp()-time.time()
            except (TypeError,ValueError,OverflowError): delay=60
        with self.db.transaction() as c:
            c.execute('INSERT INTO workspace_backoff VALUES (?,?) ON CONFLICT(project) DO UPDATE SET until=MAX(until,excluded.until)',(self.project,time.time()+max(60,delay)))

    def status(self):
        with self.db.connect() as c:
            return {'standard_tier_confirmed':self.standard_tier,'limits':{'minute':30,'day':1000},'counts':dict(c.execute('SELECT bucket,count FROM workspace_usage WHERE project=?',(self.project,)).fetchall())}
