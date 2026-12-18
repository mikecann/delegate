#!/bin/zsh
# panel-snapshot.sh <repo folder> <new folder>
#
# A panel seat's own copy of a repo as it is right now: tracked files with their
# staged and unstaged edits, plus untracked files git doesn't ignore (so not
# node_modules or build output). The copy is a clone with a git folder of its
# own, so `git worktree list` in the repo or in another seat's copy doesn't show
# it, and it has no remote, so a seat can't push or fetch into the real repo.
# Mike's files, index and refs aren't touched (`git stash create` only writes
# loose objects). Remove it with `rm -rf`. See consensus.md.
#
# It borrows the repo's objects (`--shared`), so use it for the length of a
# panel, not for keeps. Prints the base tree, also saved in
# <new folder>/.git/panel-base, for diffing what the seat changed.
set -euo pipefail

if (( $# != 2 )); then
  print -u2 -- "usage: panel-snapshot.sh <repo folder> <new folder>"
  exit 2
fi
src=${1:A} dst=${2:A}
if [[ -e $dst ]]; then
  print -u2 -- "panel-snapshot: $dst already exists"
  exit 1
fi
src=$(git -C "$src" rev-parse --show-toplevel)

sha=$(git -C "$src" stash create)
[[ -n $sha ]] || sha=$(git -C "$src" rev-parse HEAD)

git clone --quiet --shared --no-checkout -- "$src" "$dst"
git -C "$dst" remote remove origin
git -C "$dst" -c advice.detachedHead=false checkout --quiet --detach "$sha"

# Untracked files, by NUL-separated name. tar, as macOS's rsync has changed hands.
git -C "$src" ls-files -z --others --exclude-standard > "$dst/.git/panel-untracked"
if [[ -s $dst/.git/panel-untracked ]]; then
  tar -C "$src" --null -T "$dst/.git/panel-untracked" -cf - | tar -C "$dst" -xpf -
fi

# The starting tree, in a throwaway index so the copy's own index stays clean.
cp "$dst/.git/index" "$dst/.git/panel-base.index"
GIT_INDEX_FILE="$dst/.git/panel-base.index" git -C "$dst" add -A
GIT_INDEX_FILE="$dst/.git/panel-base.index" git -C "$dst" write-tree | tee "$dst/.git/panel-base"
