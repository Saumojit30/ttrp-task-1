"""TTRP check: runs every test under tests/ and prints one summary line that TTRP reads.

Do not change this file. TTRP compares it with the starter when you hand in.
"""
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

REPORT = os.path.join('.ttrp', 'results.xml')
code = subprocess.call([sys.executable, '-m', 'pytest', 'tests', '-q', '-p', 'no:cacheprovider', f'--junitxml={REPORT}'])
passed = failed = 0
try:
    for s in ET.parse(REPORT).getroot().iter('testsuite'):
        t, f, e, k = (int(s.get(x, 0)) for x in ('tests', 'failures', 'errors', 'skipped'))
        failed += f + e
        passed += t - f - e - k
except (OSError, ET.ParseError):
    failed = max(failed, 1)
print(f'TTRP-TESTS passed={passed} failed={failed}')
if passed == 0:
    print('No test passed. Add your tests under tests/ (files named test_*.py).')
sys.exit(1 if code not in (0,) or failed or passed == 0 else 0)
