#!/usr/bin/env python3
"""Verify unchanged exported files against hashes read from the deployed router."""
import hashlib,json,re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/"docs/source-export.json").read_text())
for item in manifest["files"]:
    actual=hashlib.sha256((root/item["path"]).read_bytes()).hexdigest()
    if actual!=item["sha256"]:raise SystemExit("Export mismatch: "+item["path"])
for file in root.rglob("*"):
    if not file.is_file() or ".git" in file.parts or "__pycache__" in file.parts:continue
    if re.search(rb"gdt_[A-Za-z0-9]{43}",file.read_bytes()):
        raise SystemExit("Possible deploy token in "+str(file.relative_to(root)))
print("PASS: deployed source hashes and deploy-token scan")
