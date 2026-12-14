---
name: safe-script
description: Write a shell script that deletes, archives, moves or changes permissions without harming anything else, and prove it on a throwaway tree with awkward file names. Use for any backup, rotation, clean-up or permissions script.
---

# Safe script: write it, then try to break it

1. Look first: `ls -la DIR | head -30`, `du -sh DIR`. Write one line: what the script may touch, what it must leave alone.
2. Start from this skeleton and keep its guards. Arguments, names and exit codes come from the task.
   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   dry=0
   if [ "${1:-}" = "--dry-run" ]; then dry=1; shift; fi
   [ "$#" -eq 2 ] || { echo "usage: $0 [--dry-run] DIR DAYS" >&2; exit 2; }
   dir=$1 days=$2
   case "$dir" in ""|/) echo "refusing target '$dir'" >&2; exit 2;; esac
   [ -d "$dir" ] || { echo "not a directory: $dir" >&2; exit 2; }
   case "$days" in ""|*[!0-9]*) echo "DAYS must be a whole number" >&2; exit 2;; esac
   find "$dir" -maxdepth 1 -type f -name '*.tmp' -mtime +"$days" -print0 |
   while IFS= read -r -d '' f; do
     if [ "$dry" -eq 1 ]; then printf 'would delete %s\n' "$f"; else rm -f -- "$f"; fi
   done
   ```
3. Facts for the body:
   - `-type f` and `-type d` skip symlinks. `chmod`, `chown`, `cp` and `tar -h` follow a symlink they are given, out of the folder too.
   - Newest first without `ls`: `find ... -printf '%T@ %p\0' | sort -z -rn`, cut with `tail -z -n +N`; the name is `${line#* }`.
   - Temporary files: `tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT`. Write a result under a temporary name, check it, then `mv` it into place.
   - Compare two lists of names: `find . -print0 | sort -z` for both, then `cmp`.
4. `bash -n script.sh`, then `python3 scripts/shcheck.py script.sh`. Fix each finding or say why it is not one.
5. `bash scripts/awkward-tree.sh /tmp/t1` makes a test tree: names with spaces, a newline, leading dashes and unicode, files 0 to 400 days old, symlinks (one to `/tmp/t1.outside/keep.txt`). Add the files the task is about, with known times: `touch -d '3 days ago' -- "/tmp/t1/old one.log.gz"`.
6. Record it: `(cd /tmp/t1 && find . -printf '%y %m %s %l ' -print0 | sort -z) > /tmp/before`.
7. Run with `--dry-run`: exit status 0, the output names what you expect, and the same listing in `/tmp/after` passes `cmp /tmp/before /tmp/after`.
8. Run for real, list again: only the intended entries differ, `/tmp/t1.outside/keep.txt` kept its mode and content, symlinks are still symlinks.
9. Run it again: exit status 0, no further change.
10. Failure cases (no arguments, a missing folder, `""`, a wrong number): a message on stderr, the exit status the task asks for, no change. Read the guard for `/`; do not test it by running.
