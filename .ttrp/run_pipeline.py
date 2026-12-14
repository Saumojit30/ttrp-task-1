"""TTRP check: runs your pipeline steps in order, the same way on every machine.

Each step runs only if your Makefile has it: data, describe, split, baseline, train.
(test-once is never run here: the sealed test is yours to run once.)
Do not change this file. TTRP compares it with the starter when you hand in.
"""
import subprocess
import sys

STEPS = ['data', 'describe', 'split', 'baseline', 'train']
ran, failed = [], []
for step in STEPS:
    # make -n exits 2 when the Makefile has no such target.
    if subprocess.call(['make', '-n', step], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
        continue
    print(f'--- make {step}', flush=True)
    if subprocess.call(['make', step, 'PY=' + sys.executable]) == 0:
        ran.append(step)
    else:
        failed.append(step)
        break
print(f"TTRP-PIPELINE ran={','.join(ran) or '-'} failed={','.join(failed) or '-'}")
sys.exit(1 if failed else 0)
