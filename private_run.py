"""Run two isolated account slots with per-forum sign-in and no time padding."""
import os
import pathlib
import subprocess
import sys

# Per-forum sign-in needs more headroom than the one-click endpoint.
# This is a hard ceiling to prevent a hung process, not a deliberate delay.
WORK_LIMIT_SECONDS = 900


def run_slot(secret, required=False):
    success = not required
    try:
        if secret:
            result = subprocess.run(
                [sys.executable, '-I', '-B',
                 str(pathlib.Path(__file__).resolve().with_name('signin.py')),
                 '--diagnose'],
                env={'BDUSS': secret, 'PATH': os.defpath},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=WORK_LIMIT_SECONDS, check=False,
            )
            success = result.returncode == 0
    except Exception:
        success = False
    finally:
        secret = None
    return success


def main():
    first = os.environ.pop('BDUSS', '')
    second = os.environ.pop('BDUSS_SECOND', '')
    # Never sign the same credential twice.
    if second == first:
        second = ''
    first_ok = run_slot(first, required=True)
    first = None
    second_ok = run_slot(second)
    second = None
    success = first_ok and second_ok
    print('Task completed.' if success else 'Task incomplete.')
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
