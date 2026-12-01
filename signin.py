"""Privacy-minimized Tieba sign-in; adapted from LuoSue/TiebaSignIn-1 (MIT)."""
import hashlib
import http.client
import json
import os
import re
import ssl
import sys
import time
from urllib.parse import urlencode, urljoin, urlsplit

TBS = ('tiebac.baidu.com', '/c/s/login')
LIKE = ('tiebac.baidu.com', '/c/f/forum/like')
SIGN = ('tiebac.baidu.com', '/c/c/forum/sign')
ALLOWED = {TBS, LIKE, SIGN}
BASE = {'_client_type': '2', '_client_version': '9.7.8.0',
        '_phone_imei': '000000000000000', 'model': 'MI+5', 'net_type': '1'}

class Stop(Exception):
    def __init__(self, code='UNKNOWN', status=None):
        self.code = code
        self.status = status


SAFE_CODES = {'SECRET_MISSING', 'SECRET_FORMAT', 'AUTH_REJECTED', 'AUTH_SCHEMA',
              'AUTH_NETWORK', 'LIST_NETWORK', 'SIGN_NETWORK', 'AUTH_HTTP',
              'LIST_HTTP', 'SIGN_HTTP', 'AUTH_RESPONSE', 'LIST_RESPONSE',
              'SIGN_RESPONSE', 'LIST_REJECTED', 'LIST_SCHEMA', 'SIGN_REJECTED',
              'SIGN_UNAVAILABLE', 'UNKNOWN', 'AUTH_REDIRECT_SAME', 'AUTH_REDIRECT_SLASH',
              'AUTH_REDIRECT_OTHER_BAIDU', 'AUTH_REDIRECT_OTHER', 'AUTH_REDIRECT_MISSING'}

def request(endpoint, bduss, fields=None, *, connection=None):
    if endpoint not in ALLOWED:
        raise Stop()
    stage = {TBS: 'AUTH', LIKE: 'LIST', SIGN: 'SIGN'}[endpoint]
    host, path = endpoint
    if connection is not None and connection.host != host:
        raise Stop()
    headers = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/95.0.4638.69 Safari/537.36', 'Cookie': 'BDUSS=' + bduss,
               'Accept': 'application/json'}
    body = None
    if fields is not None:
        fields = dict(fields, BDUSS=bduss)
        payload = ''.join(f'{k}={fields[k]}' for k in sorted(fields))
        fields['sign'] = hashlib.md5((payload + 'tiebaclient!!!').encode()).hexdigest().upper()
        body = urlencode(fields).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    owns_connection = connection is None
    conn = connection if connection is not None else http.client.HTTPSConnection(
        host, timeout=15, context=ssl.create_default_context())
    try:
        conn.request('POST' if body is not None else 'GET', path, body, headers)
        response = conn.getresponse()
        if endpoint == TBS and response.status in (301, 302, 303, 307, 308):
            location = response.getheader('Location')
            if not location:
                raise Stop('AUTH_REDIRECT_MISSING')
            target = urlsplit(urljoin('https://' + host + path, location))
            if target.scheme == 'https' and target.netloc == host:
                if target.path == path + '/' and not target.query and not target.fragment:
                    raise Stop('AUTH_REDIRECT_SLASH')
                if target.path == path:
                    raise Stop('AUTH_REDIRECT_SAME')
            if target.scheme == 'https' and target.hostname and (target.hostname == 'baidu.com' or target.hostname.endswith('.baidu.com')):
                raise Stop('AUTH_REDIRECT_OTHER_BAIDU')
            raise Stop('AUTH_REDIRECT_OTHER')
        if response.status != 200:
            raise Stop(stage + '_HTTP', response.status)
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise Stop(stage + '_RESPONSE')
        try:
            result = json.loads(raw)
        except (ValueError, UnicodeError):
            raise Stop(stage + '_RESPONSE') from None
        if not isinstance(result, dict):
            raise Stop(stage + '_RESPONSE')
        return result
    except (OSError, http.client.HTTPException):
        raise Stop(stage + '_NETWORK') from None
    finally:
        if owns_connection:
            conn.close()


def run(bduss, already_signed=None):
    if not bduss:
        raise Stop('SECRET_MISSING')
    if not re.fullmatch(r'[A-Za-z0-9_~.%+/=\-]+', bduss):
        raise Stop('SECRET_FORMAT')
    # Each account has its own connection; HTTPConnection reconnects normally
    # when the server explicitly closes it. Never replay ambiguous writes.
    conn = http.client.HTTPSConnection(TBS[0], timeout=15, context=ssl.create_default_context())
    try:
        return run_connected(bduss, conn, already_signed)
    finally:
        conn.close()


def run_connected(bduss, conn, already_signed=None):
    auth = request(TBS, bduss, {'_client_version': '22.15.1.0', 'bdusstoken': bduss},
                   connection=conn)
    if str(auth.get('error_code', '')) != '0':
        raise Stop('AUTH_REJECTED')
    anti = auth.get('anti')
    if not isinstance(anti, dict) or not isinstance(anti.get('tbs'), str) or not anti['tbs']:
        raise Stop('AUTH_SCHEMA')
    tbs = anti['tbs']
    forums = list_followed(bduss, conn, strict=True)
    confirmed = set(already_signed or ()) & set(forums)
    incomplete = False
    accessible = bool(confirmed)
    for fid, name in forums.items():
        if fid in confirmed:
            continue
        time.sleep(2)
        result = request(SIGN, bduss, dict(BASE, fid=fid, kw=name, tbs=tbs,
            timestamp=str(int(time.time()))), connection=conn)
        status = str(result.get('error_code', ''))
        if status == '340006':
            incomplete = True
        elif status not in ('0', '160002'):
            raise Stop('SIGN_REJECTED', status if status in ('1102', '1989', '2150040', '2280007', '540002') else None)
        else:
            accessible = True
    if not accessible:
        raise Stop('SIGN_UNAVAILABLE')
    return incomplete


def list_followed(bduss, conn, *, strict=False):
    forums = {}
    for page in range(1, 51):
        result = request(LIKE, bduss, dict(BASE, _client_id='wappc_1534235498291_488',
            **{'from': '1008621y'}, page_no=str(page), page_size='200',
            timestamp=str(int(time.time())), vcode_tag='11'), connection=conn)
        if str(result.get('error_code', '0')) != '0':
            raise Stop('LIST_REJECTED')
        if not isinstance(result.get('forum_list'), dict):
            raise Stop('LIST_SCHEMA')
        for kind in ('non-gconforum', 'gconforum'):
            items = result['forum_list'].get(kind, [])
            if isinstance(items, dict):
                items = [items]
            if not isinstance(items, list):
                raise Stop('LIST_SCHEMA')
            for item in items:
                fid, name = str(item['id']), item['name']
                if not fid.isdigit() or not isinstance(name, str) or not name:
                    raise Stop('LIST_SCHEMA')
                forums[fid] = name
        if strict and 'has_more' not in result:
            raise Stop('LIST_SCHEMA')
        more = str(result.get('has_more', '0'))
        if more == '0':
            break
        if more != '1':
            raise Stop('LIST_SCHEMA')
        time.sleep(2)
    else:
        raise Stop('LIST_SCHEMA')
    return forums


def confirmed_complete(verifier, secret):
    if verifier is None or not secret:
        return False
    try:
        return verifier(secret) == 'SIGNED_REPORTED'
    except Exception:
        return False


def main(diagnostic=False, verifier=None, snapshot_reader=None):
    secret = os.environ.pop('BDUSS', '')
    try:
        if snapshot_reader is not None:
            state, signed = snapshot_reader(secret)
            if state == 'SIGNED_REPORTED':
                print('Task completed.')
                return 0
            if state not in ('UNSIGNED_PRESENT', 'STATUS_PARTIAL'):
                raise Stop('STATUS_PRECHECK')
            incomplete = run(secret, already_signed=signed)
        else:
            if confirmed_complete(verifier, secret):
                print('Task completed.')
                return 0
            incomplete = run(secret)
        # A successful write response alone does not prove today's final state.
        if verifier is not None or snapshot_reader is not None:
            final_verifier = verifier if verifier is not None else lambda value: snapshot_reader(value)[0]
            if not confirmed_complete(final_verifier, secret):
                raise Stop('STATUS_POSTCHECK')
        elif incomplete:
            raise Stop('STATUS_POSTCHECK')
    except Stop as exc:
        # TEMP DIAGNOSTIC: surface read-only classification details
        try:
            import verify_status as _vs
            _data, _err = _vs.read_status(secret)
            if _data is None:
                print('[probe] read_err=%r' % (_err,))
            else:
                print('[probe] error_code=%r is_login=%r classify=%s' % (
                    _data.get('error_code'), _data.get('is_login'),
                    _vs.classify(_data)))
                _lf = _data.get('like_forum')
                print('[probe] like_forum_type=%s len=%s' % (
                    type(_lf).__name__, len(_lf) if isinstance(_lf, list) else 'n/a'))
        except Exception as _e:
            print('[probe] EXC %s' % type(_e).__name__)
        # Reconcile an ambiguous sign rejection only against independent full
        # read-only coverage. Never retry or treat a partial list as success.
        if exc.code == 'SIGN_REJECTED' and confirmed_complete(verifier, secret):
            print('Task completed.')
            return 0
        if diagnostic:
            if exc.code in ('SECRET_MISSING', 'SECRET_FORMAT'):
                return 10
            if exc.code == 'AUTH_REJECTED':
                return 11
            if exc.code.startswith('AUTH_'):
                return 12
            if exc.code.startswith('LIST_'):
                return 13
            if exc.code == 'SIGN_UNAVAILABLE':
                return 14
            if exc.code == 'STATUS_POSTCHECK':
                return 26
            if exc.code == 'STATUS_PRECHECK':
                return 27
            if exc.code == 'SIGN_NETWORK':
                return 17
            if exc.code == 'SIGN_HTTP':
                return 18
            if exc.code == 'SIGN_RESPONSE':
                return 19
            if exc.code == 'SIGN_REJECTED':
                return {'1102':21, '1989':22, '2150040':23, '2280007':24, '540002':25}.get(exc.status, 20)
            if exc.code.startswith('SIGN_'):
                return 15
            return 16
        print('Task incomplete. Check your account manually.')
        return 1
    except Exception:
        print('Task incomplete. Check your account manually.')
        return 1
    print('Task completed.')
    return 0

if __name__ == '__main__':
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from verify_status import check, snapshot
    raise SystemExit(main(sys.argv[1:] == ['--diagnose'], verifier=check, snapshot_reader=snapshot))
