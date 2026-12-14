"""make doctor: checks that this laptop (or Codespace) is ready, and prints the fix for anything missing."""
import importlib
import os
import shutil
import subprocess
import sys

ok = True


def say(good, what, fix=''):
    global ok
    ok = ok and good
    print(('  OK   ' if good else '  FIX  ') + what + ('' if good or not fix else '\n         -> ' + fix))


print('TTRP doctor: Data Science & ML starter\n')
v = sys.version_info
say(v >= (3, 10), f'Python {v.major}.{v.minor}',
    'Install Python 3.12 from python.org (Windows: tick "Add python.exe to PATH"), then run: make setup')
say(sys.prefix != getattr(sys, 'base_prefix', sys.prefix), 'Using the project virtual environment (.venv)',
    'Run: make setup   (it creates .venv and installs everything)')
for mod, pip in (('numpy', 'numpy'), ('pandas', 'pandas'), ('pyarrow', 'pyarrow'), ('sklearn', 'scikit-learn'),
                 ('joblib', 'joblib'), ('pytest', 'pytest')):
    try:
        importlib.import_module(mod)
        say(True, f'{pip} installed')
    except ImportError:
        say(False, f'{pip} missing', 'Run: make setup')
git = shutil.which('git')
say(bool(git), 'git installed', 'Install Git from git-scm.com (Windows: it includes Git Bash, which runs make)')
if git:
    name = subprocess.run(['git', 'config', 'user.name'], capture_output=True, text=True).stdout.strip()
    say(bool(name), 'git knows your name', 'Run: git config --global user.name "Your Name"  and  git config --global user.email "you@example.com"')
say(bool(shutil.which('make')), 'make available',
    'Windows: open Git Bash and run: winget install ezwinports.make   (or use the python commands in the Makefile)')
free = shutil.disk_usage('.').free / 2**30
say(free >= 2, f'{free:.1f} GB free disk', 'Free at least 2 GB of disk space')
for f in ('customers.csv', 'orders.csv', 'order_items.csv', 'coverage.json', 'export/order_events.jsonl'):
    say(os.path.isfile(os.path.join('data', 'raw', f)), f'data/raw/{f} present', 'Restore it from the starter: git checkout -- data/raw')
print('\nReady. Next: make data, then make test.' if ok else '\nFix the lines marked FIX, then run make doctor again.')
sys.exit(0 if ok else 1)
