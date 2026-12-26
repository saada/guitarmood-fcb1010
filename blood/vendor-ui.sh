#!/bin/sh
# Makes blood/vendor/ from Blood's package cache: the official ui packages at 0.0.23, without tests or Windows and iOS code.
# Two changes, both in package.blood: the lines about tests go, and each package names its files by
# their place in Blood's repository (pkg/ui/app/*.blood), which here is vendor/ui.app/*.blood. All code is as it came.
#   blood/vendor-ui.sh          copy
#   blood/vendor-ui.sh check    say which committed files differ from the cache
set -eu
cd "$(dirname "$0")/vendor"
cache="${BLOOD_PKG_CACHE:-$HOME/.cache/blood/v1/pkgs}"
while read -r name hash; do
    src="$cache/$hash"
    [ -d "$src" ] || { echo "no $name in the cache: $hash" >&2; exit 1; }
    (cd "$src" && find . -type f ! -name '*_tests.blood' ! -path './win/*' ! -path './ios/*') | while read -r f; do
        case "$f" in ./package.blood) how="s#\"pkg/$(echo "$name" | tr . /)/#\"vendor/$name/#g; /^    test_deps: .*verify/d; /name: \"tests\"/d; s#, exclude: \[[^]]*\]##" ;; *) how= ;; esac
        if [ "${1:-}" = check ]; then sed "$how" "$src/$f" | cmp -s - "$name/$f" || echo "differs: $name/$f"
        else mkdir -p "$name/$(dirname "$f")"; rm -f "$name/$f"; sed "$how" "$src/$f" > "$name/$f"; fi
    done
done <<END
abi f9a57b009d47427fc1678da5dcbe7cc8b981ed3a5f03338f38d9924e60764cc8
ui 2d8c5fc9a8c72a319e504cd822a4dd6c45770d2f3694f727d7c91d4114fbfb63
ui.app 477c6b5bb9afb53cc66b83e156c159160a6330dd7b17dea0114ee75511226115
ui.authority 613d3f8d55b589eae9b87fd98fce8b25b562a39602a05a841ed8c19d49ddc0eb
ui.doc 187b736f6b32b12071c0f5373afdd78f5b774c75e3a2ff429779bffe9fe9ab9a
ui.handoff c3098304e9dc99dd2c52e1e2fc5e83862a224d84109d8b65fb6fee332f3f81b6
ui.render_plan 3e1f4cd4ddf16c6c14880968f32f58c99181f683270e21d395464a37cce6a38e
ui.tokens d275be61948974cf0b468b96c8951d0096cb70eac0be945800abdc2e294dfe42
END
