"""Native Windows credential storage through HTTP, using only disposable keys.

No real installation settings/keys are read. This validates one user context,
not a second Windows account, a provider, or a native-browser acceptance gate.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import uuid

from atlas.club_names import ClubNameService
from atlas.db import Database
from atlas.llm_credentials import initialize_storage
from atlas.secret_protection import protection_available
from atlas.server_http import AtlasHttpServer
from atlas.settings import SettingsService


@unittest.skipUnless(protection_available(), "Windows user protection unavailable")
class NativeCredentialsHttpTests(unittest.TestCase):
    def test_legacy_migration_new_key_process_restart_and_slow_log_are_sanitized(self):
        with tempfile.TemporaryDirectory(prefix='atlas-native-credentials-') as folder:
            root = Path(folder)
            database = Database(root/'credentials.sqlite3')
            entered = threading.Event()
            owner = threading.get_ident()

            class ObservedDatabase:
                path = database.path

                def write_guard(self):
                    return database.write_guard()

                def connect(self):
                    if threading.get_ident() != owner:
                        entered.set()
                    return database.connect()

            db = ObservedDatabase()
            global_settings = root/'global_settings.json'
            global_settings.write_text(json.dumps({'hideWomensFootball':False}),encoding='utf-8')
            logs = root/'logs'
            logs.mkdir()
            legacy = 'atlas-synthetic-legacy-' + uuid.uuid4().hex
            fresh = 'atlas-synthetic-new-' + uuid.uuid4().hex
            with database.transaction() as conn:
                initialize_storage(conn)
                conn.execute("INSERT INTO app_settings(key,value) VALUES('llm_config',?)",
                             (json.dumps({'provider':'ollama','keys':{'gemini':legacy}}),))
            # Execute the same startup migration used by AppState, with real
            # Windows protection; no replacement crypto or credential fixtures.
            with database.connect() as conn:
                initialize_storage(conn)

            state = SimpleNamespace(database=db,club_names=ClubNameService(db),settings=SettingsService(db))
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            observed = []

            def stored():
                with database.connect() as conn:
                    return conn.execute("SELECT value FROM app_settings WHERE key='llm_config'").fetchone()[0]

            with patch('atlas.server_http.log_dir',return_value=logs), \
                 patch('atlas.settings.global_settings_path',return_value=global_settings):
                server = AtlasHttpServer(('127.0.0.1',0),state)
                # Join request workers before restoring the disposable log and
                # settings paths, including their final slow-request log write.
                server.daemon_threads = False
                thread = threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                address = f'http://127.0.0.1:{server.server_port}/api/llm/config'

                def request(payload=None, query=''):
                    data = None if payload is None else json.dumps(payload).encode('utf-8')
                    req = urllib.request.Request(address+query,data=data,headers={'Content-Type':'application/json'})
                    try:
                        response = opener.open(req,timeout=12)
                    except urllib.error.HTTPError as exc:
                        response = exc
                    with response:
                        raw = response.read().decode('utf-8')
                        self.assertEqual(response.headers.get('Cache-Control'),'no-store')
                        for key in (legacy,fresh):
                            self.assertNotIn(key,raw)
                        self.assertNotIn('dpapi:',raw)
                        result = (response.status,json.loads(raw))
                        observed.append(result)
                        return result

                try:
                    status, first = request()
                    self.assertEqual(status,200)
                    self.assertTrue(first['configured']['gemini'])
                    migrated = stored()
                    self.assertNotIn(legacy,migrated)
                    self.assertTrue(json.loads(migrated)['keys']['gemini'].startswith('dpapi:'))
                    self.assertEqual(request()[1],first)
                    self.assertEqual(stored(),migrated)

                    # Real SQLite writer contention produces an actual slow HTTP
                    # request. Neither its query nor credential body may be logged.
                    entered.clear()
                    outcome = []
                    failures = []

                    def save():
                        try:
                            outcome.append(request({'keys':{'groq':fresh}},query='?key='+fresh))
                        except BaseException as exc:
                            failures.append(exc)

                    client = threading.Thread(target=save,daemon=True)
                    with database.connect() as holder:
                        holder.execute('BEGIN IMMEDIATE')
                        client.start()
                        reached = entered.wait(5)
                        if reached:
                            time.sleep(1)
                        holder.rollback()
                    client.join(timeout=15)
                    self.assertTrue(reached)
                    self.assertFalse(client.is_alive())
                    if failures:
                        raise failures[0]
                    self.assertEqual(outcome[0][0],200)
                    self.assertTrue(outcome[0][1]['configured']['groq'])
                    protected = stored()
                    for key in (legacy,fresh):
                        self.assertNotIn(key,protected)

                    status, _ = request({'provider':fresh})
                    self.assertEqual(status,400)
                    self.assertEqual(stored(),protected)
                finally:
                    server.shutdown()
                    thread.join(timeout=10)
                    server.server_close()
                    self.assertFalse(thread.is_alive())

            child = """import hashlib,sqlite3,sys
from atlas.commission import read_llm_config
with sqlite3.connect(sys.argv[1]) as conn:
 conn.row_factory=sqlite3.Row
 keys=read_llm_config(conn)['keys']
 assert hashlib.sha256(keys['gemini'].encode()).hexdigest()==sys.argv[2]
 assert hashlib.sha256(keys['groq'].encode()).hexdigest()==sys.argv[3]
"""
            restarted = subprocess.run([sys.executable,'-B','-c',child,str(database.path),
                hashlib.sha256(legacy.encode()).hexdigest(),hashlib.sha256(fresh.encode()).hexdigest()],
                cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=25,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.assertEqual(restarted.returncode,0,'Native credential reload failed in child process')
            log = (logs/'atlas_performance.log').read_text(encoding='utf-8')
            self.assertIn('POST',log)
            self.assertIn('/api/llm/config',log)
            for key in (legacy,fresh):
                self.assertNotIn(key,log)
            self.assertNotIn('?key=',log)
            self.assertEqual(len(observed),4)
            self.summary = {'httpResponses':len(observed),'nativeLegacyMigration':True,
                            'nativeNewKeyProtection':True,'secondProcessReload':True,
                            'actualSlowHttpLogSanitized':True,'publicResponsesSanitized':True,
                            'legacyResidualBytesInOwnedDatabase':legacy.encode() in database.path.read_bytes(),
                            'secondWindowsAccountValidated':False,'providerCalled':False,'nativeUiValidated':False}
