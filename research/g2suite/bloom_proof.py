"""Explicit environment receipt for the tuned candidate recovery prerequisite."""
import json, os, subprocess, sys
from pathlib import Path
base = Path(sys.argv[1])
destination = base / 'correctness-v6-bloom'
if os.name == 'nt' and destination.exists():
    # Preserve the misquoted environment attempt; it is not tuned evidence.
    destination.rename(base / 'correctness-v6-bloom-env-unqualified')
env = dict(os.environ, PBE_ROCKS_BLOOM='1')
subprocess.run([sys.executable, '-X', 'utf8', str(Path(__file__).with_name('correctness.py')),
                '--root', str(base), '--version', 'v6', '--name', 'correctness-v6-bloom'],
               env=env, check=True)
(destination / 'environment.json').write_text(json.dumps({'PBE_ROCKS_BLOOM': env['PBE_ROCKS_BLOOM']}))
