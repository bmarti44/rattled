#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Checks that a hostile guest can't reach this computer through what doom and nginx do with its files.
# A script plays the guest, so this needs no Lean and no packages, and takes seconds.
set -eu
cd "$(dirname "$0")"
top=$(mktemp -d)
sleep 100 &
victim=$!
trap 'kill $victim 2> /dev/null; rm -rf "$top"' EXIT
mkdir -p "$top/bin" "$top/x86-run" "$top/x86-examples"
tar -c --exclude=work common.sh doom nginx | tar -x -C "$top/x86-examples"
cd "$top"

echo '#!/bin/sh' > bin/lake
printf '#!/bin/sh\ncat expected\n' > bin/curl
cat > bin/guest << 'END'
#!/bin/sh
case "$*" in
  */chocolate-doom\ *)
    for i in $(seq 71); do echo > "SDL_window$i"; echo > "$i.bmp"; done
    echo > "SDL_window
--target-directory=.."
    ln -sf ../.. 1.bmp ;;
  */sbin/nginx\ *)
    cp victim work/out/pid
    for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 1; done
    echo > work/out/never-stopped ;;
esac
END
chmod +x bin/*
PATH=$top/bin:$PATH

for example in doom nginx; do
  cd "$top/x86-examples/$example"
  mkdir -p work/root/usr/lib/x86_64-linux-gnu work/root/usr/share/games/doom
  cp packages work/root/unpacked
  cp "$top/bin/guest" work/root/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2
  echo > work/root/usr/share/games/doom/freedoom1.wad
  echo $victim > victim
  NATIVE=1 ./run.sh > work/log 2>&1 || true  # these frames aren't the expected ones
done

# Doom's script has to come to its end, where it compares the frames.
moved=$(find "$top" -name out -prune -o \( -name 'SDL_window*' -o -name '*.bmp' \) -print)
[ -z "$moved" ] || { echo "doom moved files out of the box: $moved"; exit 1; }
grep -q "isn't the expected" ../doom/work/log || { echo "doom did not come to its frames:"; cat ../doom/work/log; exit 1; }
kill -0 $victim || { echo "nginx's script killed the process that the guest named."; exit 1; }
[ ! -e work/out/never-stopped ] || { echo "nginx was not stopped."; exit 1; }
echo ok
