"""Native client through the real HTTP service, with disposable local accounts."""
from copy import deepcopy
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import selectors
import shutil
import struct
import subprocess
import tempfile
import time
import unittest

from sparky.maker.cloud import CloudClient, CloudError, CloudLinks, service_origin, account_appearance, project_appearance
from sparky.maker.project import new_project, validate_project


class CloudServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        script = Path(__file__).parents[2] / 'mohith-sites/sparky-cloud/test/native-service.mjs'
        if not node or not script.is_file():
            raise unittest.SkipTest('Native cloud integration needs Node and the sibling backend.')
        cls.process = subprocess.Popen([node, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        selector = selectors.DefaultSelector(); selector.register(cls.process.stdout, selectors.EVENT_READ)
        ready = selector.select(15); selector.close()
        if not ready:
            cls.process.terminate(); cls.process.wait(5)
            raise RuntimeError('The disposable backend did not start.')
        cls.origin = cls.process.stdout.readline().strip()
        if not cls.origin.startswith('http://127.0.0.1:'):
            cls.process.terminate(); cls.process.wait(5)
            raise RuntimeError('The disposable backend did not return a loopback address.')

    @classmethod
    def tearDownClass(cls):
        cls.process.stdin.close()
        try: cls.process.wait(10)
        except subprocess.TimeoutExpired: cls.process.terminate(); cls.process.wait(5)
        cls.process.stdout.close(); cls.process.stderr.close()

    def account(self, name):
        client = CloudClient(self.origin)
        self.assertTrue(client.accept_login(client.signin(name+'@example.test', 'unique-native-test-passphrase', name)))
        return client

    def test_local_edits_conflict_copy_history_and_metadata_survive_reopen(self):
        client = self.account('native-project')
        with tempfile.TemporaryDirectory() as root:
            links = CloudLinks(Path(root)/'links.json'); p = new_project('Desktop project')
            saved = client.save_project(p); links.remember(client, saved)
            self.assertEqual(p['revision'], 0)
            reopened = CloudLinks(links.path)
            self.assertEqual(reopened.revision(client, p['id']), 1)
            metadata = links.path.read_text()
            self.assertNotIn(client.token, metadata); self.assertNotIn(client.user['email'], metadata)
            second = CloudClient(self.origin); second.accept_login(second.signin('native-project@example.test', 'unique-native-test-passphrase'))
            other = deepcopy(p); other['name'] = 'Edited on web'; second.save_project(other, 1)
            p['name'] = 'My offline edits'; before = deepcopy(p)
            with self.assertRaises(CloudError) as failure: client.save_project(p, reopened.revision(client, p['id']))
            self.assertEqual(failure.exception.code, 'revision_conflict'); self.assertEqual(p, before)
            copy = client.save_project(p, copy=True); self.assertNotEqual(copy['id'], p['id'])
            self.assertEqual(client.get_project(p['id'])['name'], 'Edited on web')
            self.assertEqual(client.get_project(p['id'], 1)['name'], 'Desktop project')
            exported = client.request('/api/account/export', max_bytes=30*1024*1024)
            self.assertEqual(len(exported['projects']), 2)
            client.request('/api/projects/'+copy['id'], 'DELETE', {'expectedRevision': copy['revision']})
            self.assertEqual(len(client.projects()['projects']), 1)

    def test_pagination_profile_and_custom_theme(self):
        client = self.account('native-list')
        for i in range(23): client.save_project(new_project(f'Project {i}'))
        first = client.projects(); second = client.projects(first['nextCursor'])
        self.assertEqual(len(first['projects']), 20); self.assertEqual(len(second['projects']), 3)
        self.assertIsNone(second['nextCursor'])
        ids = [p['id'] for p in first['projects']+second['projects']]; self.assertEqual(len(set(ids)), 23)
        theme = {'theme':'midnight','accent':'#80aaee','customColors':{'bg':'#10151c','text':'#ffffff'},'fontScale':1.15,'reducedMotion':True}
        client.request('/api/account', 'PATCH', {'displayName':'Native Maker','appearance':account_appearance(theme)})
        account = client.request('/api/account')
        self.assertEqual(account['user']['displayName'], 'Native Maker')
        self.assertEqual(project_appearance(account['user']['appearance']), theme)
        p = new_project(); p['appearance'] = project_appearance(account['user']['appearance']); validate_project(p)

    def test_authenticator_recovery_signin_and_native_logout_revokes_bearer(self):
        client = self.account('native-mfa')
        setup = client.request('/api/auth/mfa/enroll', 'POST', {})
        key = base64.b32decode(setup['secret'] + '='*((-len(setup['secret']))%8))
        digest = hmac.new(key, struct.pack('>Q', int(time.time())//30), hashlib.sha1).digest()
        offset = digest[-1]&15; code = str((int.from_bytes(digest[offset:offset+4], 'big')&0x7fffffff)%1000000).zfill(6)
        recovery = client.request('/api/auth/mfa/confirm', 'POST', {'code':code})['recoveryCodes']
        other = CloudClient(self.origin)
        self.assertFalse(other.accept_login(other.signin('native-mfa@example.test', 'unique-native-test-passphrase')))
        self.assertIsNone(other.token)
        self.assertTrue(other.accept_login(other.complete_mfa(recovery[0], True)))
        self.assertTrue(other.request('/api/account')['mfa']['enabled'])
        other.request('/api/auth/signout', 'POST', {})
        with self.assertRaises(CloudError) as failure: other.request('/api/account')
        self.assertEqual(failure.exception.status, 401)
        other.clear(); self.assertIsNone(other.token); self.assertIsNone(other.user)

    def test_account_deletion_preserves_shared_identity(self):
        client = self.account('native-delete'); client.save_project(new_project())
        result = client.request('/api/account', 'DELETE', {'confirm':'DELETE SPARKY DATA'})
        self.assertTrue(result['identityRetained'])
        with self.assertRaises(CloudError): client.request('/api/account')
        client.clear(); client.accept_login(client.signin('native-delete@example.test', 'unique-native-test-passphrase'))
        self.assertEqual(client.request('/api/account')['usage']['projects'], 0)

    def test_redirects_and_oversize_responses_are_rejected(self):
        client = CloudClient(self.origin)
        with self.assertRaises(CloudError): client.request('/api/qa-redirect', public=True)
        self.assertEqual(client.request('/api/qa-probes', public=True)['probes'], 0)
        with self.assertRaisesRegex(CloudError, 'size'): client.request('/api/qa-large', public=True, max_bytes=100)


class CloudBoundaryTests(unittest.TestCase):
    def test_service_origin_never_uses_credentials_or_cleartext_remote_hosts(self):
        for value in ['http://example.test', 'https://name:password@example.test', 'file:///etc/passwd',
                      'https://example.test/api', 'https://example.test/?token=secret', 'https://example.test/#token',
                      'https://example.test\\@elsewhere.test', 'https://example.test:bad']:
            with self.subTest(value=value), self.assertRaises(CloudError): service_origin(value)
        self.assertEqual(service_origin('https://example.test/'), 'https://example.test')
        self.assertEqual(service_origin('http://127.0.0.1:5056'), 'http://127.0.0.1:5056')

    def test_revision_metadata_is_partitioned_by_account_and_service(self):
        with tempfile.TemporaryDirectory() as root:
            links = CloudLinks(Path(root)/'links.json')
            client = CloudClient('https://one.example.test'); client.user = {'id':'alice'}
            p = new_project(); p['revision'] = 2; links.remember(client, p)
            client.user = {'id':'bob'}; self.assertIsNone(links.revision(client,p['id']))
            client.user = {'id':'alice'}; client.origin = 'https://two.example.test'
            self.assertIsNone(links.revision(client,p['id']))


if __name__ == '__main__': unittest.main()
