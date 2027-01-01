#!/usr/bin/env bash
# Runs inside the sandbox that run.sh builds: display, throwaway base, Anki.
# Not for direct use: run.sh sets the environment this reads.
set -euo pipefail

# Rule 1 of run.sh, checked before anything else runs.
if [ -e "$CB_SMOKE_REAL_ANKI2" ] && [ -n "$(ls -A "$CB_SMOKE_REAL_ANKI2")" ]; then
    echo "ABORT: $CB_SMOKE_REAL_ANKI2 is visible and not empty in the sandbox" >&2
    exit 90
fi
echo "real Anki2 folder hidden: $(ls -A "$CB_SMOKE_REAL_ANKI2" 2>/dev/null | wc -l) entries"
if [ -w "$(dirname "$CB_SMOKE_REAL_ANKI2")" ]; then
    echo "ABORT: the home folder is writable in the sandbox" >&2
    exit 90
fi

python=$(dirname "$CB_SMOKE_ANKI")/python
base=$CB_SMOKE_RUN/base
log=$CB_SMOKE_OUT/anki.log

"$python" "$(dirname "$0")/prepare_base.py" "$base"

# With no GPU in the sandbox a vendor EGL library can crash the X server while
# probing for one: keep to Mesa's software path where it is installed.
mesa_egl=/usr/share/glvnd/egl_vendor.d/50_mesa.json
[ -f "$mesa_egl" ] && export __EGL_VENDOR_LIBRARY_FILENAMES=$mesa_egl

export DISPLAY=:99
mkdir -m 1777 /tmp/.X11-unix
Xvfb "$DISPLAY" -screen 0 "${CB_SMOKE_SCREEN}x24" -nolisten tcp \
    >"$CB_SMOKE_OUT/xvfb.log" 2>&1 &
for _ in $(seq 50); do
    [ -S /tmp/.X11-unix/X99 ] && break
    sleep 0.1
done
[ -S /tmp/.X11-unix/X99 ] || { echo "Xvfb did not start" >&2; exit 91; }

# Leaving the pid namespace ends Xvfb and anything Anki left behind.
status=0
QT_QPA_PLATFORM=xcb "$CB_SMOKE_ANKI" -b "$base" -p "User 1" \
    >"$log" 2>&1 || status=$?
echo "anki exit status: $status"
exit "$status"
