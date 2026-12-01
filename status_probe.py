"""Read-only status probe used by validate_run diagnostics. Never prints the secret."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_status

secret = os.environ.get('BDUSS', '')
print('[probe] secret_present=%s len=%d' % (bool(secret), len(secret)))
try:
    data, err = verify_status.read_status(secret)
    print('[probe] read_status_err=%r' % (err,))
    if data is not None:
        print('[probe] error_code=%r is_login=%r' % (data.get('error_code'), data.get('is_login')))
        print('[probe] keys=%r' % (list(data.keys())[:25],))
        lf = data.get('like_forum')
        print('[probe] like_forum_type=%s len=%s' % (type(lf).__name__, len(lf) if isinstance(lf, list) else 'n/a'))
        if isinstance(lf, list) and lf and isinstance(lf[0], dict):
            f0 = lf[0]
            print('[probe] f0_keys=%r' % (list(f0.keys())[:25],))
            print('[probe] f0_is_sign=%r f0_is_forbidden=%r f0_forum_id=%r' % (
                f0.get('is_sign'), f0.get('is_forbidden'), f0.get('forum_id')))
        print('[probe] classify=%s' % verify_status.classify(data))
except Exception as e:
    print('[probe] EXC %s %s' % (type(e).__name__, str(e)[:300]))
