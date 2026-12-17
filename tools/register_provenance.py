import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from supply_chain.provenance import register_from_manifest

p = argparse.ArgumentParser()
p.add_argument("--version", required=True)
p.add_argument("--owner", required=True)
p.add_argument("--source", required=True)
a = p.parse_args()
print("Registered", register_from_manifest(a.version, a.owner, a.source), "new record(s)")
