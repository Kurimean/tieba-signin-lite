"""One-off diagnostic: print read-only status classification, never the secret."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_status

secret = os.environ.get('BDUSS', '')
print('secret_present:', bool(secret), 'len:', len(secret))
try:
    data, err = verify_status.read_status(secret)
    print('read_status error:', err)
    if data is not None:
        print('error_code:', repr(data.get('error_code')))
        print('is_login:', repr(data.get('is_login')))
        print('top_level_keys:', list(data.keys())[:25])
        lf = data.get('like_forum')
        print('like_forum type:', type(lf).__name__, 'len:', len(lf) if isinstance(lf, list) else 'n/a')
        if isinstance(lf, list) and lf:
            f0 = lf[0]
            if isinstance(f0, dict):
                print('first forum keys:', list(f0.keys())[:25])
                print('first forum is_sign:', repr(f0.get('is_sign')),
                      'is_forbidden:', repr(f0.get('is_forbidden')),
                      'forum_id:', repr(f0.get('forum_id')))
        print('classify:', verify_status.classify(data))
except Exception as e:
    print('EXC:', type(e).__name__, str(e)[:300])
