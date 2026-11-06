"""Exercise actual Qt account controls against the disposable HTTP backend."""
import os
import tempfile
import time
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-cloud-ui-')
import unittest
from PyQt6.QtWidgets import QApplication, QPushButton
from sparky.maker.cloud import CloudClient, CloudLinks
from sparky.maker.project import MakerProject
from sparky.maker.workspace import MakerWindow
from sparky.ide.theme import load_fonts
from sparky.paths import ASSETS_DIR
from tests import test_maker_cloud as cloud_fixture


class CloudUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cloud_fixture.CloudServiceTests.setUpClass.__func__(cls)
        cls.app = QApplication.instance() or QApplication([])
        load_fonts(ASSETS_DIR)

    @classmethod
    def tearDownClass(cls):
        cloud_fixture.CloudServiceTests.tearDownClass.__func__(cls)

    def wait(self, condition, seconds=25):
        deadline = time.monotonic()+seconds
        while time.monotonic()<deadline:
            self.app.processEvents()
            if condition(): return
            time.sleep(.01)
        self.fail('Native cloud UI did not reach the expected state.')

    def click(self, panel, text):
        next(b for b in panel.findChildren(QPushButton) if b.text()==text).click()

    def test_signup_save_conflict_cancel_copy_theme_and_logout(self):
        w = MakerWindow(); w.project = MakerProject(); w.refresh(True); w.go('Account'); w.show()
        panel = w.cloud_panel
        try:
            panel.origin.setText(self.origin); panel.email.setText('native-ui@example.test')
            panel.password.setText('unique-native-ui-passphrase'); panel.display_name.setText('Native UI')
            self.click(panel, 'Create account')
            self.assertEqual(panel.password.text(), '')
            self.wait(lambda: not panel.busy and panel.pages.currentIndex()==2)
            self.assertIn('Native UI', panel.account_summary.text())
            self.click(panel, 'Save to cloud'); self.wait(lambda: not panel.busy)
            original_id = w.project.data['id']
            self.assertEqual(panel.links.revision(panel.client, original_id), 1)
            web = CloudClient(self.origin)
            web.accept_login(web.signin('native-ui@example.test', 'unique-native-ui-passphrase'))
            remote = web.get_project(original_id); remote['name'] = 'Changed on web'; web.save_project(remote, 1)
            w.project.change(lambda p:p.update(name='Desktop edits')); w.refresh()
            self.click(panel, 'Save to cloud'); self.wait(lambda: not panel.busy)
            self.assertTrue(panel.conflict.isVisible()); self.assertEqual(w.project.data['name'], 'Desktop edits')
            w.confirm_replace = lambda: False
            self.click(panel, 'Open latest cloud version'); self.wait(lambda: not panel.busy)
            self.assertEqual(panel.links.revision(panel.client, original_id), 1)
            self.assertEqual(w.project.data['name'], 'Desktop edits')
            self.click(panel, 'Save a copy'); self.wait(lambda: not panel.busy)
            self.assertEqual(w.project.data['id'], original_id)
            self.assertEqual(web.get_project(original_id)['name'], 'Changed on web')
            self.click(panel, 'Refresh projects'); self.wait(lambda: not panel.busy)
            self.assertEqual(panel.project_list.count(), 2)
            panel.project_list.setCurrentRow(0)
            self.assertTrue(panel.open_button.isEnabled())
            panel.search.setText('no such project')
            self.assertFalse(panel.open_button.isEnabled())
            self.assertIsNone(panel.selected())
            panel.search.clear()
            w.project.change(lambda p:p['appearance'].update(theme='midnight',accent='#80aaee',fontScale=1.15,customColors={'bg':'#10151c'})); w.refresh()
            self.click(panel, 'Account settings'); panel.settings_tabs.setCurrentIndex(1)
            self.app.processEvents()
            self.assertTrue(panel.settings_dialog.isVisible())
            self.click(panel, 'Save current appearance to account'); self.wait(lambda: not panel.busy)
            w.project.change(lambda p:p['appearance'].update(theme='daylight',accent='#d97757',fontScale=1,customColors={})); w.refresh()
            self.click(panel, 'Load account appearance'); self.wait(lambda: not panel.busy)
            self.assertEqual(w.project.data['appearance']['customColors']['bg'], '#10151c')
            self.assertEqual(w.project.data['appearance']['fontScale'], 1.15)
            self.assertIn('2/100 projects', panel.account_summary.text())
            output = Path('/tmp/sparky-native-cloud'); output.mkdir(exist_ok=True)
            self.click(panel, 'Done')
            self.app.processEvents()
            self.assertGreater(panel.project_list.visualItemRect(panel.project_list.item(0)).height(), 150)
            w.grab().save(str(output/'account.png'))
            w.go('Start'); self.app.processEvents(); w.grab().save(str(output/'overview-dark.png'))
            w.theme_toggle.click(); self.app.processEvents(); w.grab().save(str(output/'overview-light.png'))
            w.go('Account'); self.app.processEvents(); w.grab().save(str(output/'account-light.png'))
            self.click(panel, 'Account settings'); panel.settings_tabs.setCurrentIndex(0)
            self.click(panel, 'Sign out'); self.wait(lambda: not panel.busy)
            self.assertIsNone(panel.client.token); self.assertEqual(panel.pages.currentIndex(), 0)
            self.assertEqual(w.project.data['name'], 'Desktop edits')
        finally:
            self.wait(lambda: not panel.busy)
            w.confirm_replace = lambda: True
            w.close(); self.app.processEvents()


if __name__ == '__main__': unittest.main()
