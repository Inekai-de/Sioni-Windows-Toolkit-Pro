"""Explicit local acceptance mode; cannot select or write a live user profile."""
from __future__ import annotations

import json
import secrets
from pathlib import Path

REQUEST_NAME = '.sioni-acceptance-request.json'
REPORT_NAME = '.sioni-acceptance-result.json'
NONCE_ENV = 'SIONI_ACCEPTANCE_NONCE'


def read_request(root: Path, environment: dict[str, str]) -> dict:
    path = root / REQUEST_NAME
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
        raise ValueError('Missing/invalid isolated acceptance request')
    request = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(request, dict) or request.get('schema') != 1:
        raise ValueError('Unknown acceptance request schema')
    nonce = request.get('nonce')
    actual = environment.get(NONCE_ENV, '')
    if not isinstance(nonce, str) or len(nonce) != 64 or not actual or not secrets.compare_digest(nonce, actual):
        raise ValueError('Acceptance request does not match this launch')
    session = request.get('session')
    if not isinstance(session, str) or len(session) != 64:
        raise ValueError('Missing acceptance session binding')
    if environment.get('SIONI_WINDOWS_TOOLKIT_PRO_DATA_DIR'):
        raise ValueError('External storage override is not allowed in acceptance mode')
    if request.get('phase') not in ('write', 'verify') or request.get('isolated_test') is not True:
        raise ValueError('Explicit isolated test phase is required')
    if request['phase'] == 'verify' and request.get('expected_language') not in ('de', 'en', 'fr', 'es', 'it', 'pt'):
        raise ValueError('Missing verified language expectation')
    if request.get('root') != str(root.resolve()):
        raise ValueError('Acceptance request is bound to another distribution')
    flag = root / 'portable.flag'
    if flag.is_symlink() or not flag.is_file():
        raise ValueError('Acceptance probes require an isolated portable profile')
    data = root / 'Data'
    if data.is_symlink() or (data.exists() and data.resolve() != root.resolve() / 'Data'):
        raise ValueError('Acceptance data may not point outside the isolated root')
    if request['phase'] == 'write' and data.exists() and any(data.iterdir()):
        raise ValueError('Write probe refuses existing user data')
    if request['phase'] == 'verify':
        owner = data / '.acceptance-owner'
        if owner.is_symlink() or not owner.is_file() or owner.read_text(encoding='ascii') != session:
            raise ValueError('Verify probe is not bound to its own test data')
    if (root / REPORT_NAME).is_symlink():
        raise ValueError('Acceptance report may not be a symbolic link')
    return request
