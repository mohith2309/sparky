"""Bounded native cloud transport. Credentials remain in memory only."""
from copy import deepcopy
import hashlib
import ipaddress
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

from .project import ProjectError, identifier, validate_project


class CloudError(ProjectError):
    def __init__(self, message, status=0, code='cloud_error', details=None):
        super().__init__(message)
        self.status, self.code, self.details = status, code, details or {}


def service_origin(value):
    value = value.strip()
    try:
        parsed = urlsplit(value)
        host, port = parsed.hostname, parsed.port
        loopback = host == 'localhost'
        try:
            loopback = loopback or ipaddress.ip_address(host or '').is_loopback
        except ValueError:
            pass
        if (parsed.scheme not in ('https', 'http') or not host or parsed.username or parsed.password
                or parsed.path not in ('', '/') or parsed.query or parsed.fragment
                or any(ord(c) < 33 for c in value) or '\\' in value
                or (parsed.scheme == 'http' and not loopback)):
            raise ValueError()
        hostname = '[' + host + ']' if ':' in host else host.encode('idna').decode('ascii')
        return f'{parsed.scheme}://{hostname}' + (f':{port}' if port else '')
    except (ValueError, UnicodeError):
        raise CloudError('Use an HTTPS cloud address, or HTTP on localhost for development.') from None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class CloudClient:
    def __init__(self, origin):
        self.origin = service_origin(origin)
        self.token = None
        self.user = None
        self.challenge = None

    def clear(self):
        self.token = self.user = self.challenge = None

    def accept_login(self, result):
        self.clear()
        if result.get('mfaRequired'):
            challenge = result.get('challengeId')
            if not isinstance(challenge, str) or not 1 <= len(challenge) <= 200:
                raise CloudError('The sign-in response was invalid.')
            self.challenge = challenge
            return False
        token, user = result.get('accessToken'), result.get('user')
        if (not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9._~-]{1,8192}', token)
                or not isinstance(user, dict) or not isinstance(user.get('id'), str)):
            raise CloudError('The sign-in response was invalid.')
        self.token, self.user = token, user
        return True

    def request(self, path, method='GET', body=None, *, public=False, max_bytes=1024*1024):
        if not re.fullmatch(r'/api/[A-Za-z0-9/?=&_.%-]+', path) or '..' in path:
            raise CloudError('Unsupported cloud request.')
        headers = {'Accept': 'application/json', 'User-Agent': 'SparkyMaker/4.0-native'}
        if not public:
            if not self.token:
                raise CloudError('Sign in to use your cloud space.', 401, 'authentication_required')
            headers['Authorization'] = 'Bearer ' + self.token
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
            if len(data) > 550000:
                raise CloudError('This request exceeds the cloud size limit. Keep your local copy.')
            headers['Content-Type'] = 'application/json'
        request = Request(self.origin + path, data=data, headers=headers, method=method)
        try:
            response = build_opener(NoRedirect()).open(request, timeout=15)
        except HTTPError as error:
            response = error
        except (URLError, TimeoutError, OSError):
            raise CloudError('Could not reach the cloud service. Your local project is preserved.') from None
        try:
            with response:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise CloudError('Cloud response exceeds the supported size.')
                if response.headers.get_content_type() != 'application/json':
                    raise CloudError('The cloud address did not return the Sparky API. Check the address.')
                try:
                    result = json.loads(raw)
                except (UnicodeError, ValueError):
                    raise CloudError('The cloud service returned invalid JSON.') from None
                if not isinstance(result, dict):
                    raise CloudError('The cloud service returned an invalid response.')
                if not 200 <= response.status < 300:
                    details = result.get('error', {})
                    if not isinstance(details, dict): details = {}
                    message = details.get('message', 'The cloud request failed. Try again.')
                    raise CloudError(str(message)[:500], response.status, str(details.get('code', 'cloud_error')), details)
                return result
        except (URLError, TimeoutError, OSError):
            raise CloudError('The cloud request was interrupted. Check the cloud list before retrying a save.') from None

    def signin(self, email, password, display_name=None):
        body = {'email': email.strip(), 'password': password}
        if display_name is not None: body['displayName'] = display_name.strip()
        return self.request('/api/auth/' + ('signup' if display_name is not None else 'signin'), 'POST', body, public=True)

    def complete_mfa(self, code, recovery=False):
        return self.request('/api/auth/mfa', 'POST', {'challengeId': self.challenge,
            'recoveryCode' if recovery else 'code': code.strip()}, public=True)

    def projects(self, after=None):
        return self.request('/api/projects?' + urlencode({'limit': 20, **({'after': after} if after else {})}))

    def get_project(self, project_id, revision=None):
        path = '/api/projects/' + project_id
        if revision is not None: path += '/history/' + str(revision)
        result = self.request(path)
        validate_project(result.get('project'))
        return result['project']

    def save_project(self, project, revision=None, copy=False):
        candidate = deepcopy(validate_project(project))
        if copy:
            candidate['id'] = identifier()
            candidate['name'] = candidate['name'][:105] + ' (cloud copy)'
            revision = None
        if len(json.dumps(candidate, ensure_ascii=False).encode()) > 524288:
            raise CloudError('Cloud projects are limited to 512 KiB. Your local project can still be saved.')
        body = {'project': candidate}
        if revision is None:
            body['releaseVersion'] = '4.0'
            result = self.request('/api/projects', 'POST', body)
        else:
            body['expectedRevision'] = revision
            result = self.request('/api/projects/' + candidate['id'], 'PUT', body)
        saved = result.get('project')
        validate_project(saved)
        if saved['id'] != candidate['id']:
            raise CloudError('The cloud returned a different project. Your local project is preserved.')
        return saved


class CloudLinks:
    """Non-secret, per-origin/account revision metadata survives app restarts."""
    def __init__(self, path):
        self.path = Path(path)
        self.entries = {}
        if self.path.is_file() and not self.path.is_symlink() and self.path.stat().st_size <= 262144:
            try:
                data = json.loads(self.path.read_text())
                if isinstance(data, dict):
                    self.entries = {key: value for key, value in data.items()
                        if re.fullmatch(r'[a-f0-9]{64}', key) and type(value) is int and value > 0}
            except (ValueError, OSError):
                pass

    @staticmethod
    def key(client, project_id):
        if not client.user: raise CloudError('Sign in to use your cloud space.')
        return hashlib.sha256(json.dumps([client.origin, client.user['id'], project_id]).encode()).hexdigest()

    def revision(self, client, project_id):
        return self.entries.get(self.key(client, project_id))

    def remember(self, client, project):
        self.entries[self.key(client, project['id'])] = project['revision']
        self.entries = dict(list(self.entries.items())[-1000:])
        self.write()

    def forget(self, client, project_id):
        self.entries.pop(self.key(client, project_id), None)
        self.write()

    def write(self):
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise CloudError('Cloud revision metadata must use a regular file.')
        from ..ide.projects import atomic_write
        atomic_write(self.path, json.dumps(self.entries))


def account_appearance(appearance):
    from ..ide.design import THEMES
    return {'preset': appearance['theme'], 'mode': 'dark' if THEMES[appearance['theme']]['dark'] else 'light',
            'accent': appearance['accent'], 'customColors': deepcopy(appearance.get('customColors', {})),
            'fontScale': appearance.get('fontScale', 1), 'reducedMotion': appearance.get('reducedMotion', False)}


def project_appearance(value):
    from ..ide.design import THEMES
    key = value.get('preset')
    if key not in THEMES: key = 'midnight' if value.get('mode') == 'dark' else 'daylight'
    return {'theme': key, 'accent': value.get('accent', THEMES[key]['accent']),
            'customColors': deepcopy(value.get('customColors', {})), 'fontScale': value.get('fontScale', 1),
            'reducedMotion': value.get('reducedMotion', False)}
