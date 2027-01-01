#!/usr/bin/env bash
# Smoke-check the add-on inside a real, installed Anki, headless and sandboxed.
#
#   tests/real_anki/run.sh [options]
#
#     --worktree DIR     add-on checkout to test (default: the one this file is in)
#     --deck KIND        empty | small | big   (default: small)
#                        small and big are generated with tests/synthetic_deck.py
#     --cards N          card count for a generated deck (small: 300, big: 35000)
#     --collection FILE  use a copy of this .anki2 instead of generating one
#     --size WxH         Anki window size (default: 1400x900)
#     --screen WxH       virtual screen; the layout scenario widens the window
#                        up to this (default: 2200x1200)
#     --only PATTERN     run only scenarios whose name matches this regex
#     --out DIR          results folder (default: <scratch>/runs/<time>-<deck>)
#     --timeout SEC      hard limit for the whole Anki run (default: 1800)
#     --anki FILE        Anki launcher (default: the installed launcher's venv)
#
#   CB_SMOKE_SCRATCH   scratch folder for decks and runs
#                      (default: ${TMPDIR:-/tmp}/cb-real-anki)
#
# SAFETY RULES. The owner's Anki data must never be opened, read or written.
#
#   1. Anki is only ever started by this script, inside bwrap, with an empty
#      tmpfs mounted over the real Anki2 data folder. sandbox.sh checks that
#      the folder is empty before anything else and aborts if it is not.
#   2. Anki always gets `-b <throwaway base>` inside the run folder. HOME and
#      XDG_DATA_HOME point into the run folder too, so even Anki's default base
#      folder is a throwaway.
#   3. LOGNAME and USER are a test value, so Anki's single-instance key differs
#      from the owner's Anki. Nothing outside the sandbox is signalled: the
#      sandbox has its own pid namespace and dies with this script.
#   4. Everything but the run folder is read-only or hidden, and there is no
#      network. The add-on under test is therefore read-only as well.
#   5. A collection is never opened in place. --collection copies the file into
#      the run folder first, and refuses a file inside the real Anki2 folder:
#      copy it out by hand (plain cp) and pass the copy.
#   6. No checkout is ever placed in a real addons21 folder. The throwaway
#      base's addons21 holds symlinks to the worktree and to the driver.
#
# Real-deck content may end up in the screenshots and results of a run: keep
# them in the scratch folder, out of reports, commits and PR text.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
worktree=$(cd "$here/../.." && pwd)
deck=small cards= collection= size=1400x900 screen=2200x1200 only= out= timeout=1800
anki=
scratch=${CB_SMOKE_SCRATCH:-${TMPDIR:-/tmp}/cb-real-anki}

while [ $# -gt 0 ]; do
    case $1 in
        --worktree) worktree=$(cd "$2" && pwd); shift 2 ;;
        --deck) deck=$2; shift 2 ;;
        --cards) cards=$2; shift 2 ;;
        --collection) collection=$(realpath "$2"); shift 2 ;;
        --size) size=$2; shift 2 ;;
        --screen) screen=$2; shift 2 ;;
        --only) only=$2; shift 2 ;;
        --out) out=$2; shift 2 ;;
        --timeout) timeout=$2; shift 2 ;;
        --anki) anki=$2; shift 2 ;;
        -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

# The real data folder is named from the password database, not from $HOME,
# which a caller may have changed.
real_home=$(getent passwd "$(id -u)" | cut -d: -f6)
real_anki2=$real_home/.local/share/Anki2
anki=${anki:-$real_home/.local/share/AnkiProgramFiles/.venv/bin/anki}
[ -x "$anki" ] || { echo "no Anki launcher at $anki (see --anki)" >&2; exit 2; }
[ -f "$worktree/manifest.json" ] || { echo "$worktree is not an add-on checkout" >&2; exit 2; }
case $deck in empty|small|big) ;; *) echo "unknown --deck: $deck" >&2; exit 2 ;; esac
[ -n "$collection" ] && deck=given
case $deck in
    small) cards=${cards:-300} ;;
    big) cards=${cards:-35000} ;;
esac

scratch=$(mkdir -p "$scratch" && cd "$scratch" && pwd)
out=${out:-$scratch/runs/$(date +%Y%m%d-%H%M%S)-$deck}
mkdir -p "$out" "$scratch/decks"
out=$(cd "$out" && pwd)
case "$scratch/" in "$real_anki2"/*) echo "scratch is inside $real_anki2" >&2; exit 2 ;; esac
case "$out/" in "$real_anki2"/*) echo "--out is inside $real_anki2" >&2; exit 2 ;; esac
case "$worktree/" in "$real_anki2"/*)
    echo "the worktree is inside $real_anki2, which the sandbox hides;" \
         "use a worktree outside it" >&2; exit 2 ;;
esac

run=$out/sandbox
rm -rf "$run" "$out"/*.png "$out/results.json"
mkdir -p "$run/home" "$run/base" "$run/runtime"
if [ -n "$collection" ]; then
    case "$collection" in "$real_anki2"/*)
        echo "refusing to read $collection: copy it out of $real_anki2 first" >&2
        exit 2 ;;
    esac
    cp "$collection" "$run/given.anki2"
fi

hide=()
for dir in "$real_anki2" "${XDG_DATA_HOME:+$XDG_DATA_HOME/Anki2}"; do
    [ -n "$dir" ] && [ -d "$dir" ] && hide+=(--tmpfs "$dir")
done

# --tmpfs /tmp comes before the binds, so a scratch folder under /tmp shows
# through. /run holds the session's D-Bus and display sockets: hidden.
set +e
timeout --kill-after=10 "$timeout" bwrap \
    --unshare-net --unshare-pid --unshare-ipc --die-with-parent --new-session \
    --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run \
    "${hide[@]}" \
    --bind "$scratch/decks" "$scratch/decks" \
    --bind "$out" "$out" \
    --clearenv \
    --setenv PATH "$PATH" --setenv LANG "${LANG:-C.UTF-8}" \
    --setenv HOME "$run/home" --setenv XDG_DATA_HOME "$run/home/.local/share" \
    --setenv XDG_RUNTIME_DIR "$run/runtime" \
    --setenv USER cbtest --setenv LOGNAME cbtest \
    --setenv PYTHONDONTWRITEBYTECODE 1 --setenv PYTHONUNBUFFERED 1 \
    --setenv CB_SMOKE_REAL_ANKI2 "$real_anki2" \
    --setenv CB_SMOKE_ANKI "$anki" \
    --setenv CB_SMOKE_WORKTREE "$worktree" \
    --setenv CB_SMOKE_DRIVER "$here/driver" \
    --setenv CB_SMOKE_DECKS "$scratch/decks" \
    --setenv CB_SMOKE_RUN "$run" \
    --setenv CB_SMOKE_OUT "$out" \
    --setenv CB_SMOKE_DECK "$deck" --setenv CB_SMOKE_CARDS "$cards" \
    --setenv CB_SMOKE_SIZE "$size" --setenv CB_SMOKE_SCREEN "$screen" \
    --setenv CB_SMOKE_ONLY "$only" \
    --chdir "$run" \
    bash "$here/sandbox.sh"
status=$?
set -e

case $status in
    124|137) echo "timed out after $timeout s: the sandbox was killed" >&2 ;;
esac
if [ -f "$out/results.json" ]; then
    python3 "$here/summarize.py" "$out/results.json"
else
    echo "no results.json: Anki did not reach the driver (see $out/anki.log)" >&2
    [ "$status" -ne 0 ] || status=1
fi
echo "results: $out"
exit "$status"
