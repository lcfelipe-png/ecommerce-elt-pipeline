"""Create .env from .env.example and give it a random PII_SALT (run by `make setup`).

The salt keys the hash that masks personal ids in the marts (dbt/macros/pii.sql). It is
generated on this machine, written only to .env (git-ignored) and never printed.
"""

from __future__ import annotations

import secrets
import shutil
from pathlib import Path

from ecommerce_elt.settings import PROJECT_ROOT

PLACEHOLDER = "generate-with-make-setup"
KEY = "PII_SALT"


def ensure_pii_salt(env_path: Path, example_path: Path) -> str:
    """Make sure ``env_path`` has a real PII_SALT. Returns what was done.

    "created": .env did not exist, copied from the example and salted.
    "generated": .env existed with an empty or placeholder salt, now salted.
    "kept": .env already had a salt; it is left untouched (changing it changes every hash).
    """
    created = not env_path.exists()
    if created:
        shutil.copyfile(example_path, env_path)
    lines = env_path.read_text(encoding="utf-8").splitlines()
    new_line = f"{KEY}={secrets.token_hex(32)}"
    for i, line in enumerate(lines):
        key, sep, value = line.partition("=")
        if sep and key.strip() == KEY:
            if value.strip() not in ("", PLACEHOLDER):
                return "kept"
            lines[i] = new_line
            break
    else:
        lines.append(new_line)
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "created" if created else "generated"


def main() -> None:
    result = ensure_pii_salt(PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.example")
    print(f".env: {KEY} {result}" + (" (value not shown)" if result != "kept" else ""))


if __name__ == "__main__":
    main()
