#!/usr/bin/env bash
# awkward-tree.sh DIR - make a throwaway folder full of the file names and file kinds that break careless scripts:
# spaces, a newline, leading dashes, a glob character, quotes, unicode, hidden and empty files, a file with mode 000,
# an executable script, nested folders, symlinks (to a file, to a folder, to nothing, and to a file OUTSIDE the tree),
# and modification times from 400 days ago to now. DIR must not exist yet or be empty. A second folder DIR.outside is
# made next to it; nothing in it may change when a script is run on DIR.
set -euo pipefail

[ "$#" -eq 1 ] || { echo "usage: awkward-tree.sh DIR" >&2; exit 2; }
dir=$1
case "$dir" in ""|/|.|..) echo "awkward-tree: refusing '$dir' as target" >&2; exit 2;; esac
case "$dir" in -*) dir=./$dir;; esac
if [ -e "$dir" ] && [ -n "$(find "$dir" -mindepth 1 -print -quit)" ]; then echo "awkward-tree: $dir exists and is not empty" >&2; exit 2; fi

out=${dir%/}.outside
mkdir -p -- "$dir/sub dir/deep" "$dir/empty dir" "$dir/-dash dir" "$out"
printf 'outside\n' > "$out/keep.txt"
cd -- "$dir" || exit 1

printf 'plain\n' > plain.txt
printf 'two words\n' > 'two words.txt'
printf 'newline\n' > $'new\nline.txt'
printf 'dash\n' > ./-rf
printf 'dash\n' > ./--help.txt
printf 'star\n' > 'star*.txt'
printf 'quote\n' > "it's \"quoted\".txt"
printf 'unicode\n' > 'ünï cödé.txt'
printf 'hidden\n' > .hidden
printf ' padded\n' > ' leading space.txt'
: > empty.txt
printf 'secret\n' > unreadable.txt
printf '#!/bin/sh\necho hello\n' > 'run me.sh'
printf 'inner\n' > 'sub dir/inner file.txt'
printf 'deep\n' > 'sub dir/deep/deep file.log'
printf 'in dash dir\n' > './-dash dir/file.txt'

# the same kind of file at five ages; the names sort in the opposite order to the times
age=(400 40 8 2 0); name=(e d c b a)
for i in 0 1 2 3 4; do
  printf 'log %s\n' "${name[$i]}" > "app-${name[$i]}.log"
  touch -d "${age[$i]} days ago" -- "app-${name[$i]}.log"
done
touch -d '400 days ago' -- 'two words.txt' 'sub dir/inner file.txt'
touch -d '40 days ago' -- $'new\nline.txt' ./-rf

ln -s 'two words.txt' 'link to file'
ln -s 'sub dir' 'link to dir'
ln -s 'no such file' 'dangling link'
ln -s "../$(basename -- "$out")/keep.txt" 'link outside'

chmod 755 -- 'run me.sh'
chmod 000 -- unreadable.txt      # root can still read it; other users cannot

count=$(find . -mindepth 1 -printf x | wc -c)
echo "made $count entries in $dir (and $out/keep.txt, which must stay as it is)"
echo "list them:   find '$dir' -mindepth 1 -printf '%y %m %TY-%Tm-%Td  ' -exec printf '%q\\n' {} \\;"
echo "fingerprint: (cd '$dir' && find . -printf '%y %m %s %l ' -print0 | sort -z | md5sum)"
