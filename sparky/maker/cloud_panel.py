"""Responsive native account UI; HTTP work never runs on the Qt GUI thread."""
from copy import deepcopy
import json
import os

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget, QDialog, QTabWidget, QMenu)

from ..ide.projects import atomic_write, user_root
from .cloud import CloudClient, CloudError, CloudLinks, account_appearance, project_appearance
from .project import identifier, validate_project
from .ui import card, compact, text, ProjectCards


def label(text=''):
    item = QLabel(text)
    item.setWordWrap(True)
    item.setTextFormat(Qt.TextFormat.PlainText)
    return item


def button(text, action):
    item = QPushButton(text)
    item.clicked.connect(lambda _=False: action())
    return item


class JobSignals(QObject):
    finished = pyqtSignal(object, object)


class Job(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = JobSignals()

    def run(self):
        try:
            result = self.action()
            self.signals.finished.emit(result, None)
        except (CloudError, ValueError, OSError) as error:
            self.signals.finished.emit(None, error)
        except Exception:
            self.signals.finished.emit(None, CloudError('The cloud operation could not finish. Your local project is preserved.'))
        finally:
            self.action = None


class CloudPanel(QWidget):
    project_ready = pyqtSignal(object)
    appearance_ready = pyqtSignal(object)
    status_changed = pyqtSignal(str)

    def __init__(self, current_project, parent=None, metadata_path=None):
        super().__init__(parent)
        self.current_project = current_project
        self.client = None
        self.links = CloudLinks(metadata_path or user_root() / '.maker' / 'cloud-links.json')
        self.busy = False
        self._closed = False
        self._job = self._callback = self._error_callback = None
        self._cursor = None
        self._account = None
        self._refresh_notice = None
        self._conflict_id = None
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 32, 24, 20); root.setSpacing(16)
        root.addWidget(text('YOUR PRIVATE SPACE', 'MakerEyebrow'))
        root.addWidget(text('Your projects, anywhere.', 'MakerDisplay'))
        root.addWidget(text('Back up an idea. Pick it up on another device. Keep making.', 'MakerCaption'))
        self.pages = QStackedWidget(); root.addWidget(self.pages, 1)
        self.pages.addWidget(self.signin_page())
        self.pages.addWidget(self.mfa_page())
        self.pages.addWidget(self.account_page())
        self.status = label('Cloud is optional. Enter the private service address to connect.')
        self.status.setObjectName('MakerCaption')
        root.addWidget(self.status)

    def tell(self, message):
        self.status.setText(message)
        self.status_changed.emit(message)

    def set_colors(self, palette, scale):
        self.project_list.set_colors(palette, scale)

    def update_current_project(self, project):
        self.current_name.setText(project['name'])
        self.current_name.setToolTip(project['name'])

    def signin_page(self):
        widget = QWidget(); outer = QVBoxLayout(widget); outer.setContentsMargins(0, 12, 0, 0)
        panel, layout = card(); panel.setMaximumWidth(540)
        layout.addWidget(text('Welcome back.', 'MakerTitle'))
        layout.addWidget(text('Sign in to your private cloud workspace.', 'MakerCaption'))
        form = QFormLayout(); form.setSpacing(12)
        self.origin = QLineEdit(os.environ.get('SPARKY_CLOUD_URL', ''))
        self.origin.setPlaceholderText('https://your-private-service'); form.addRow('Cloud address', self.origin)
        self.email = QLineEdit(); self.email.setMaxLength(254); form.addRow('Email', self.email)
        self.password = QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMaxLength(128); form.addRow('Password', self.password)
        self.display_name = QLineEdit(); self.display_name.setMaxLength(80); form.addRow('Name for new account', self.display_name)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(compact(button('Sign in', self.signin), True)); row.addWidget(compact(button('Create account', lambda: self.signin(True))))
        row.addStretch(); layout.addLayout(row)
        layout.addWidget(compact(button('Reset password', self.reset_password)))
        layout.addWidget(text('New passwords need at least 12 characters. Your session ends when you close Sparky.', 'MakerCaption'))
        outer.addWidget(panel); outer.addStretch()
        return widget

    def mfa_page(self):
        widget = QWidget(); layout = QVBoxLayout(widget)
        layout.addWidget(label('Complete sign-in with your authenticator or an unused recovery code.'))
        self.mfa_code = QLineEdit(); self.mfa_code.setMaxLength(100)
        self.mfa_code.setEchoMode(QLineEdit.EchoMode.Password)
        self.mfa_code.setAccessibleName('Authenticator or recovery code'); layout.addWidget(self.mfa_code)
        self.recovery = QCheckBox('Use a recovery code'); layout.addWidget(self.recovery)
        row = QHBoxLayout(); row.addWidget(button('Verify code', self.verify_mfa))
        row.addWidget(button('Back to sign-in', self.clear_session)); layout.addLayout(row)
        return widget

    def account_page(self):
        widget = QWidget(); layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 8, 0, 0); layout.setSpacing(20)
        row = QHBoxLayout()
        self.usage_summary = text('', 'MakerCaption'); row.addWidget(self.usage_summary, 1)
        row.addWidget(compact(button('Account settings', self.show_settings)))
        layout.addLayout(row)
        current, content = card()
        content.addWidget(text('ON THIS DEVICE', 'MakerEyebrow'))
        self.current_name = text('', 'MakerTitle'); content.addWidget(self.current_name)
        row = QHBoxLayout(); row.setSpacing(12)
        row.addWidget(text('Save an editable backup to your cloud.', 'MakerCaption'), 1)
        row.addWidget(compact(button('Save to cloud', self.save_current), True))
        row.addWidget(compact(button('Save a copy', lambda: self.save_current(True))))
        content.addLayout(row); layout.addWidget(current)
        row = QHBoxLayout()
        row.addWidget(text('Cloud projects', 'MakerTitle')); row.addStretch()
        self.search = QLineEdit(); self.search.setPlaceholderText('Find a project…'); self.search.setMaximumWidth(260)
        self.search.setAccessibleName('Search cloud projects'); self.search.textChanged.connect(self.filter_projects)
        row.addWidget(self.search)
        row.addWidget(compact(button('Refresh projects', self.refresh_projects))); layout.addLayout(row)
        self.empty = text('Your next idea belongs here.\nSave your current project to start your collection.', 'MakerCaption')
        layout.addWidget(self.empty)
        self.project_list = ProjectCards()
        self.project_list.setAccessibleName('Cloud projects')
        self.project_list.itemActivated.connect(lambda _: self.open_selected())
        layout.addWidget(self.project_list, 1)
        row = QHBoxLayout()
        self.open_button = compact(button('Open selected', self.open_selected)); self.open_button.setEnabled(False)
        row.addWidget(self.open_button)
        self.project_actions = compact(button('More actions', lambda: None)); menu = QMenu(self)
        menu.addAction('Saved versions', self.versions); menu.addSeparator()
        menu.addAction('Delete selected cloud project…', self.delete_selected)
        self.project_actions.setMenu(menu); self.project_actions.setEnabled(False); row.addWidget(self.project_actions)
        self.project_list.itemSelectionChanged.connect(self.selection_changed)
        row.addStretch()
        self.more = compact(button('Load more', self.more_projects)); self.more.setEnabled(False); row.addWidget(self.more)
        layout.addLayout(row)
        self.conflict = label(); self.conflict.hide(); layout.addWidget(self.conflict)
        self.reload_conflict = compact(button('Open latest cloud version', self.open_conflict)); self.reload_conflict.hide(); layout.addWidget(self.reload_conflict)
        self.build_settings()
        return widget

    def selection_changed(self):
        selected = bool(self.project_list.selectedItems())
        self.open_button.setEnabled(selected); self.project_actions.setEnabled(selected)

    def filter_projects(self):
        query = self.search.text().casefold().strip()
        visible = 0
        for i in range(self.project_list.count()):
            item = self.project_list.item(i)
            hidden = query not in item.data(Qt.ItemDataRole.UserRole)['name'].casefold()
            item.setHidden(hidden); visible += not hidden
            if hidden: item.setSelected(False)
        self.empty.setText('No projects match your search.' if self.project_list.count() else 'Your next idea belongs here.\nSave your current project to start your collection.')
        self.empty.setVisible(not visible)
        self.selection_changed()

    def build_settings(self):
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle('Account settings'); self.settings_dialog.resize(620, 560)
        layout = QVBoxLayout(self.settings_dialog); layout.setContentsMargins(24, 24, 24, 24); layout.setSpacing(16)
        layout.addWidget(text('Account settings', 'MakerTitle'))
        self.settings_tabs = QTabWidget(); layout.addWidget(self.settings_tabs, 1)
        profile = QWidget(); content = QVBoxLayout(profile); content.setSpacing(12)
        self.account_summary = label(); content.addWidget(self.account_summary)
        self.profile_name = QLineEdit(); self.profile_name.setMaxLength(80)
        form = QFormLayout(); form.addRow('Display name', self.profile_name); content.addLayout(form)
        row = QHBoxLayout()
        for name, action in [('Save profile', self.save_profile), ('Refresh account', self.refresh_account), ('Sign out', self.signout)]:
            row.addWidget(compact(button(name, action)))
        content.addLayout(row); content.addStretch(); self.settings_tabs.addTab(profile, 'Profile')
        appearance = QWidget(); content = QVBoxLayout(appearance); content.setSpacing(12)
        content.addWidget(text('Your workspace, on every device.', 'MakerTitle'))
        content.addWidget(text('Save your current colors and text size, or apply the appearance you saved earlier.', 'MakerCaption'))
        content.addWidget(compact(button('Save current appearance to account', self.save_appearance)))
        content.addWidget(compact(button('Load account appearance', self.load_appearance)))
        content.addStretch(); self.settings_tabs.addTab(appearance, 'Appearance')
        security = QWidget(); content = QVBoxLayout(security); content.setSpacing(12)
        content.addWidget(text('Security & your data', 'MakerTitle'))
        for name, action in [('Send verification email', self.verify_email), ('Authenticator & donations in browser', self.open_browser), ('Export my account data', self.export_account), ('Delete my Sparky cloud data…', self.delete_account)]:
            control = compact(button(name, action))
            if name.startswith('Delete'): control.setObjectName('MakerDanger')
            content.addWidget(control)
        content.addStretch(); self.settings_tabs.addTab(security, 'Security & data')
        self.settings_status = text('', 'MakerCaption'); layout.addWidget(self.settings_status)
        self.status_changed.connect(self.settings_status.setText)
        layout.addWidget(compact(button('Done', self.settings_dialog.hide)), 0, Qt.AlignmentFlag.AlignRight)

    def show_settings(self):
        self.settings_dialog.show(); self.settings_dialog.raise_(); self.settings_dialog.activateWindow()

    def start(self, message, action, callback=None, on_error=None):
        if self.busy or self._closed: return
        self.busy = True; self.pages.setEnabled(False); self.settings_tabs.setEnabled(False); self.tell(message)
        self._callback, self._error_callback = callback, on_error
        self._job = Job(action)
        self._job.signals.finished.connect(self.finish)
        QThreadPool.globalInstance().start(self._job)

    @pyqtSlot(object, object)
    def finish(self, result, error):
        callback, on_error = self._callback, self._error_callback
        self._callback = self._error_callback = self._job = None
        self.busy = False
        if self._closed: return
        self.pages.setEnabled(True)
        self.settings_tabs.setEnabled(True)
        try:
            if error:
                if on_error: on_error(error)
                if isinstance(error, CloudError) and error.status == 401 and self.client and self.client.token:
                    self.clear_session()
                self.tell(str(error))
            elif callback:
                callback(result)
            else:
                self.tell(result.get('message', 'Done.') if isinstance(result, dict) else 'Done.')
        except (CloudError, ValueError, OSError) as failure:
            self.tell(str(failure))
        except (KeyError, TypeError, AttributeError):
            self.tell('The cloud response did not match the expected format. Your local project is preserved.')

    def connect_client(self):
        self.client = CloudClient(self.origin.text())
        self.origin.setText(self.client.origin)
        return self.client

    def signin(self, signup=False):
        try:
            client = self.connect_client()
            email, password = self.email.text(), self.password.text()
            name = self.display_name.text() or 'Maker' if signup else None
            self.password.clear()
            self.start('Signing in…', lambda: client.signin(email, password, name), self.signed_in)
        except ValueError as error:
            self.tell(str(error))

    def signed_in(self, result):
        if self.client.accept_login(result):
            self.pages.setCurrentIndex(2); self.refresh_account()
        else:
            self.pages.setCurrentIndex(1); self.tell('Enter your authenticator code to finish signing in.')
            self.mfa_code.setFocus()

    def verify_mfa(self):
        code, recovery, client = self.mfa_code.text(), self.recovery.isChecked(), self.client
        self.mfa_code.clear()
        self.start('Checking your code…', lambda: client.complete_mfa(code, recovery), self.signed_in)

    def reset_password(self):
        try:
            client, email = self.connect_client(), self.email.text()
            self.password.clear()
            self.start('Requesting a reset email…', lambda: client.request('/api/auth/password-reset', 'POST', {'email': email}, public=True))
        except ValueError as error:
            self.tell(str(error))

    def clear_session(self):
        if self.client: self.client.clear()
        self.password.clear(); self.mfa_code.clear(); self.profile_name.clear()
        self._account = None; self._cursor = None; self._conflict_id = None
        self._refresh_notice = None
        self.account_summary.clear(); self.project_list.clear(); self.more.setEnabled(False)
        self.settings_dialog.hide(); self.usage_summary.clear(); self.search.clear()
        self.conflict.hide(); self.reload_conflict.hide(); self.pages.setCurrentIndex(0)
        self.tell('Signed out. Your local project remains available.')

    def signout(self):
        client = self.client
        self.start('Signing out…', lambda: client.request('/api/auth/signout', 'POST', {}),
            lambda _: self.clear_session(), lambda _: self.clear_session())

    def refresh_account(self):
        client = self.client
        self.start('Loading your account…', lambda: client.request('/api/account'), self.account_loaded)

    def account_loaded(self, data):
        self._account = data
        user, usage, limits = data['user'], data['usage'], data['limits']
        self.client.user = user
        self.profile_name.setText(user.get('displayName', ''))
        self.usage_summary.setText(f'{user.get("displayName", "Maker")}  ·  {usage["projects"]}/{limits["projects"]} projects  ·  {usage["bytes"]/1048576:.2f} of {limits["bytes"]/1048576:.0f} MB used')
        releases = ', '.join(r['version'] for r in data.get('releases', []) if r.get('accessible')) or 'No private releases approved'
        self.account_summary.setText(f'{user.get("displayName", "Maker")} · {user.get("email", "")}\n'
            f'{usage["projects"]}/{limits["projects"]} projects · {usage["bytes"]/1048576:.2f}/{limits["bytes"]/1048576:.0f} MiB used\n'
            f'Email: {"verified" if user.get("emailVerified") else "verification needed"} · '
            f'Authenticator: {"enabled" if data.get("mfa", {}).get("enabled") else "not enabled"}\nAvailable releases: {releases}')
        self.refresh_projects()

    def refresh_projects(self):
        client = self.client
        self.start('Loading cloud projects…', lambda: client.projects(), lambda data: self.projects_loaded(data, True))

    def more_projects(self):
        if not self._cursor: return
        client, cursor = self.client, self._cursor
        self.start('Loading more projects…', lambda: client.projects(cursor), self.projects_loaded)

    def projects_loaded(self, data, reset=False):
        if reset: self.project_list.clear()
        existing = {self.project_list.item(i).data(Qt.ItemDataRole.UserRole)['id'] for i in range(self.project_list.count())}
        for project in data['projects']:
            if project['id'] in existing: continue
            item = QListWidgetItem(f'{project["name"]} · cloud revision {project["revision"]} · {project["bytes"]/1024:.1f} KiB')
            item.setData(Qt.ItemDataRole.UserRole, project); self.project_list.addItem(item)
        self._cursor = data.get('nextCursor'); self.more.setEnabled(bool(self._cursor))
        self.more.setVisible(bool(self._cursor)); self.filter_projects()
        self.tell(self._refresh_notice or (f'{self.project_list.count()} cloud projects loaded.' if self.project_list.count() else 'Your cloud space is ready. Save your current project to begin.'))
        self._refresh_notice = None

    def selected(self):
        selection = self.project_list.selectedItems()
        item = selection[0] if selection else None
        if not item: self.tell('Choose a cloud project first.'); return None
        return item.data(Qt.ItemDataRole.UserRole)

    def open_selected(self):
        project = self.selected()
        if project: self.open_id(project['id'])

    def open_id(self, project_id):
        client = self.client
        self.start('Opening the cloud project…', lambda: client.get_project(project_id), self.project_loaded)

    def project_loaded(self, project):
        self.tell('Cloud project received. Review the opened project and keep a local backup.')
        self.project_ready.emit(project)

    def record_opened(self, project):
        if project['revision'] > 0:
            self.links.remember(self.client, project)
        self._conflict_id = None; self.conflict.hide(); self.reload_conflict.hide()

    def save_current(self, copy=False):
        try:
            snapshot, client = deepcopy(self.current_project()), self.client
            revision = self.links.revision(client, snapshot['id'])
            def saved(project):
                self.links.remember(client, project)
                self._conflict_id = None; self.conflict.hide(); self.reload_conflict.hide()
                self._refresh_notice = f'Saved {project["name"]} as cloud revision {project["revision"]}.'
                self.refresh_account()
            def failed(error):
                if isinstance(error, CloudError) and error.code in ('revision_conflict', 'project_exists'):
                    self._conflict_id = snapshot['id']
                    self.conflict.setText('The cloud has another version. Your local edits are preserved. Save a cloud copy, or open the latest cloud version. Local saving is also available.')
                    self.conflict.show(); self.reload_conflict.show()
            self.start('Saving a private cloud copy…' if copy else 'Saving to your private cloud space…',
                lambda: client.save_project(snapshot, revision, copy), saved, failed)
        except (ValueError, OSError) as error:
            self.tell(str(error))

    def open_conflict(self):
        if self._conflict_id: self.open_id(self._conflict_id)

    def versions(self):
        project = self.selected()
        if not project: return
        client = self.client
        def choose(data):
            revisions = data['revisions']
            if not revisions: self.tell('No earlier cloud versions are available yet.'); return
            labels = [f'Revision {r["revision"]} · {r["updatedAt"]}' for r in revisions]
            selected, ok = QInputDialog.getItem(self, 'Cloud history', 'Open a previous version as a new editable copy:', labels, 0, False)
            if not ok: return
            revision = revisions[labels.index(selected)]['revision']
            def restored(old):
                old['id'] = identifier(); old['revision'] = 0; old['name'] = old['name'][:100] + ' (restored copy)'
                self.project_ready.emit(old)
                self.tell('Opened a copy of the previous version. Save it locally or to cloud when ready.')
            self.start('Loading a previous version…', lambda: client.get_project(project['id'], revision), restored)
        self.start('Loading cloud history…', lambda: client.request('/api/projects/' + project['id'] + '/history'), choose)

    def delete_selected(self):
        project = self.selected()
        if not project: return
        answer = QMessageBox.question(self, 'Delete cloud project?', f'Delete {project["name"]} and its saved cloud versions? Local project files remain available.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes: return
        client = self.client
        def deleted(_):
            self.links.forget(client, project['id']); self.refresh_account()
        self.start('Deleting the selected cloud project…', lambda: client.request('/api/projects/' + project['id'], 'DELETE', {'expectedRevision': project['revision']}), deleted)

    def save_profile(self):
        client, name = self.client, self.profile_name.text()
        self.start('Saving your profile…', lambda: client.request('/api/account', 'PATCH', {'displayName': name}), lambda _: self.refresh_account())

    def verify_email(self):
        client = self.client
        self.start('Requesting verification email…', lambda: client.request('/api/auth/verify-email', 'POST', {}),
            lambda data: self.tell(data.get('message') or ('Your email is already verified.' if data.get('alreadyVerified') else 'Verification email requested. After verifying, sign in again.')))

    def save_appearance(self):
        client, appearance = self.client, account_appearance(self.current_project()['appearance'])
        self.start('Saving your appearance…', lambda: client.request('/api/account', 'PATCH', {'appearance': appearance}),
            lambda _: self.tell('Your complete appearance is saved to your account.'))

    def load_appearance(self):
        client = self.client
        def loaded(data):
            appearance = project_appearance(data['user']['appearance'])
            candidate = deepcopy(self.current_project()); candidate['appearance'] = appearance; validate_project(candidate)
            self.appearance_ready.emit(appearance); self.tell('Account appearance applied to the current project.')
        self.start('Loading account appearance…', lambda: client.request('/api/account'), loaded)

    def export_account(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export Sparky account data', 'sparky-account.json', 'JSON (*.json)')
        if not path: return
        client = self.client
        def saved(data):
            atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2)); self.tell('Account profile and project export saved.')
        self.start('Exporting account data…', lambda: client.request('/api/account/export', max_bytes=30*1024*1024), saved)

    def delete_account(self):
        text, ok = QInputDialog.getText(self, 'Delete Sparky cloud data', 'This deletes Sparky cloud projects, history, profile and alpha access. The shared sign-in identity remains. Type DELETE SPARKY DATA to confirm:')
        if not ok or text != 'DELETE SPARKY DATA': return
        client = self.client
        self.start('Deleting your Sparky cloud data…', lambda: client.request('/api/account', 'DELETE', {'confirm': text}), lambda _: self.clear_session())

    def open_browser(self):
        if self.client: QDesktopServices.openUrl(QUrl(self.client.origin + '/signin?next=/alpha/4.0/'))

    def shutdown(self):
        self._closed = True
        if self.client: self.client.clear()
        self.password.clear(); self.mfa_code.clear()
        self._callback = self._error_callback = None
