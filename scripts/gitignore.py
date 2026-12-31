"""Normalize ignore files without changing rule order or escaped spaces."""

import os
import stat
import sys
import tempfile
from pathlib import Path

MAX_BYTES = 1 << 20


def normalize(raw):
    if b"\0" in raw:
        raise ValueError("unexpected NUL byte")
    previous = None
    lines = []
    issues = []
    for number, line in enumerate(raw.split(b"\n"), 1):
        line = line.removesuffix(b"\r")
        rule = line.rstrip(b" ")
        escapes = len(rule) - len(rule.rstrip(b"\\"))
        if escapes % 2 and rule != line:
            rule += b" "

        if b"\r" in rule:
            issues.append((number, "Unexpected carriage return"))
        elif rule and not rule.startswith(b"#"):
            if rule in (b"!", b"/", b"!/"):
                issues.append((number, "Empty pattern"))
            elif escapes % 2 and rule.endswith(b"\\"):
                issues.append((number, "Trailing escape"))
            elif rule == previous:
                issues.append((number, "Duplicate consecutive rule"))
            previous = rule
        lines.append(rule)

    result = b"\n".join(lines).rstrip(b"\n")
    return (result + b"\n" if result else b""), issues


def format_file(path):
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError("expected a regular file")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(path, flags), "rb") as stream:
            original = os.fstat(stream.fileno())
            if not stat.S_ISREG(original.st_mode):
                raise ValueError("expected a regular file")
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("ignore file exceeds 1 MiB")
        result, issues = normalize(raw)
        for number, issue in issues:
            print(f"{path}:{number}: {issue}", file=sys.stderr)
        if not issues and result != raw:
            with tempfile.TemporaryDirectory(dir=path.parent) as folder:
                temp = Path(folder) / "rules"
                temp.write_bytes(result)
                temp.chmod(stat.S_IMODE(original.st_mode) & 0o777)
                current = path.lstat()
                if (
                    not os.path.samestat(original, current)
                    or original.st_ctime_ns != current.st_ctime_ns
                ):
                    raise ValueError("file changed while formatting")
                temp.replace(path)
        return bool(issues)
    except (OSError, ValueError) as error:
        print(f"{path}: {error}", file=sys.stderr)
        return True


if __name__ == "__main__":
    failures = [format_file(Path(arg)) for arg in sys.argv[1:]]
    sys.exit(any(failures))
