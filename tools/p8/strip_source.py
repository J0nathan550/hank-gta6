"""Copies a .character without the importer's .glb inside (it is optional; VicePeds before 1.0.4 had none).
  python strip_source.py <in.character> <out.character>
With the .glb, VicePeds builds the character into Jason's place with its own builder, which knows no moving cloth. Without it VicePeds
always uses the finished model, and the file is smaller. All other parts stay byte for byte.
"""
import hashlib
import json
import struct
import sys

with open(sys.argv[1], "rb") as f:
    d = f.read()
form, n = struct.unpack_from("<II", d, 8)
about, start = json.loads(d[16:16 + n]), (16 + n + 15) // 16 * 16
parts = {k: d[start + at:start + at + size] for k, (at, size, _) in about["parts"].items() if k != "source"}
if any(hashlib.sha256(b).hexdigest() != about["parts"][k][2] for k, b in parts.items()):
    raise SystemExit("the file is damaged")
data = bytearray()
about["parts"] = {}
for k, b in parts.items():
    data += bytes(-len(data) % 16)
    about["parts"][k] = [len(data), len(b), hashlib.sha256(b).hexdigest()]
    data += b
head = json.dumps(about, ensure_ascii=False).encode()
head = d[:8] + struct.pack("<II", form, len(head)) + head
with open(sys.argv[2], "wb") as f:
    f.write(head + bytes(-len(head) % 16) + data)
print(f"{len(d):,} -> {16 + len(data) + len(head):,} bytes; parts: {', '.join(parts)}")
