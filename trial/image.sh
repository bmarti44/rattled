#!/bin/bash
# image.sh: after a build from the seed in src/rattle, the image alone on the machine: as it is, and in other splits, each of
# those twice. Then a compiler with each, as compilers/NAME.
set -euo pipefail
shopt -s inherit_errexit
top=$PWD
mkdir -p images compilers out
cat > note.sh <<END
#!/bin/bash
# Cargo runs rustc through this, which notes when each crate began and ended.
name=; last=; for it; do [ "\$last" != --crate-name ] || name=\$it; last=\$it; done
began=\$(date +%s)
status=0; $top/src/rattle/bootstrap/for-musl.sh "\$@" || status=\$?
echo "\$name \$began \$(date +%s)" >> $top/times
exit \$status
END
chmod +x note.sh
cd src/rattle
source bootstrap/steps.sh
RUSTC_WRAPPER=$top/note.sh
manifest=bootstrap/image/Cargo.toml

# variant NAME [SCRIPT]: SCRIPT is sed's, for the image's Cargo.toml.
variant() {
  local began
  echo "== $1"
  git checkout -q $manifest
  [ -z "${2:-}" ] || sed -i "$2" $manifest
  sed -n '/^\[profile.release\]/,$p' $manifest | grep -vE '^(#|$)' | xargs
  rm -rf "$PWD/build/cargo" "$top/times"
  laid_out=
  began=$SECONDS
  build_image > "$top/out/$1.log" 2>&1 || { tail -n 20 "$top/out/$1.log"; return 1; }
  echo "$1: $((SECONDS - began)) s, $(sha256sum < $image | cut -c1-16), $(stat -c %s $image) bytes"
  sort -k2,2n "$top/times" | awk 'NR == 1 { first = $2 } $3 - $2 > 9 { printf "   %s from %d to %d s\n", $1, $2 - first, $3 - first }'
  cp $image "$top/images/$1"
}
elab='s/^codegen-units = 1$/&\npackage.antt-elab.codegen-units = 16/'
thin='s/^codegen-units = 1$/codegen-units = 16/; s/^lto = "fat"$/lto = "thin"/'
variant plain
variant elab-16 "$elab"
variant thin-16 "$thin"
variant elab-16-again "$elab"
variant thin-16-again "$thin"
git checkout -q $manifest
for it in elab-16 thin-16; do
  cmp "$top/images/$it" "$top/images/$it-again" && echo "$it: THE SAME BYTES twice" || echo "$it: OTHER BYTES the second time"
done
for it in plain elab-16 thin-16; do
  link build/stage4/rattle build/stage5 rattle --image "$top/images/$it"
  mv build/stage5/rattle "$top/compilers/$it"
done
sha256sum "$top"/compilers/* build/rattle
cmp "$top/compilers/plain" build/rattle
