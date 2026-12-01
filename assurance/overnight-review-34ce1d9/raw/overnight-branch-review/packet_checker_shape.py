"""Inspect the pinned verifier's compiled obligations without executing packet code."""
import ast
import dis
import hashlib
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
path = here.parents[1] / "assurance/reviewer-transport-fede3ad/checks.py"
raw = path.read_bytes()
result = {"python": sys.version.split()[0], "source_sha256": hashlib.sha256(raw).hexdigest(),
          "assert_statement_count": sum(isinstance(node, ast.Assert)
                                        for node in ast.walk(ast.parse(raw))),
          "compiled_checks": []}
for level in (0, 1):
    instructions = list(dis.get_instructions(compile(raw, str(path), "exec", optimize=level)))
    result["compiled_checks"].append({
        "optimization": level,
        "assertion_loads": sum(op.opname == "LOAD_ASSERTION_ERROR" for op in instructions),
        "summary_present": any(isinstance(op.argval, str) and op.argval.startswith("Verified ")
                               for op in instructions),
    })
print(json.dumps(result, sort_keys=True))
