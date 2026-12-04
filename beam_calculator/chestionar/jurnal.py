"""Jurnal tranzacțional append-only; reviziile păstrează răspunsurile originale."""
import json
import sqlite3
import os
from pathlib import Path
from datetime import datetime, timezone


class Jurnal:
    def __init__(self, cale):
        # Un singur utilizator al aceleiași sesiuni: previne predicții concurente/stale.
        self.lock = open(str(cale)+'.lock','a+b')
        self.lock.seek(0,2)
        if self.lock.tell()==0:
            self.lock.write(b'0')
            self.lock.flush()
        self.lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            self.lock.close()
            raise RuntimeError('Acest jurnal este deja deschis într-o altă fereastră. Folosește alt --jurnal.') from exc
        try: self.db = sqlite3.connect(str(cale))
        except Exception:
            self.lock.close()
            raise
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS evenimente (id INTEGER PRIMARY KEY, tip TEXT NOT NULL, date TEXT NOT NULL, timp TEXT NOT NULL)')
        self.db.commit()

    def scrie(self, tip, date):
        with self.db:
            cur = self.db.execute('INSERT INTO evenimente(tip,date,timp) VALUES (?,?,?)',
                                  (tip,json.dumps(date,ensure_ascii=False,allow_nan=False),datetime.now(timezone.utc).isoformat()))
        return cur.lastrowid

    def citeste(self):
        return [(i,t,json.loads(d)) for i,t,d in self.db.execute('SELECT id,tip,date FROM evenimente ORDER BY id')]

    def inchide(self):
        self.db.close()
        if not self.lock.closed: self.lock.close()
