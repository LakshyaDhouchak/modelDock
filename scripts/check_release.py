"""Fail if the built wheel is incomplete or a release tag disagrees with its version."""

import re
import sys
import zipfile
from pathlib import Path

(wheel,) = Path("dist").glob("*.whl")
with zipfile.ZipFile(wheel) as z:
    names = z.namelist()
    page = z.read("modeldock/web/dist/index.html").decode()
for ref in re.findall(r'(?:src|href)="/(assets/[^"]+)"', page):
    if f"modeldock/web/dist/{ref}" not in names:
        sys.exit(f"Missing dashboard asset: {ref}")
for required in ("modeldock/py.typed", "THIRD_PARTY_LICENSES.txt"):
    if not any(n.endswith(required) for n in names):
        sys.exit(f"Missing from wheel: {required}")
version = wheel.name.split("-")[1]
if len(sys.argv) > 1 and sys.argv[1] != f"v{version}":
    sys.exit(f"Tag {sys.argv[1]} does not match version {version}")
print(f"OK: {wheel.name}")
