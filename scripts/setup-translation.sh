#!/usr/bin/env bash
# Optional. Fetch the translation models and convert them for CTranslate2
# (decisions/0027). Not vendored; see NOTICE.
#
#   ./scripts/setup-translation.sh          every configured language
#   ./scripts/setup-translation.sh fr ru    just these
#   ./scripts/setup-translation.sh --force  convert again
#
# Converting needs torch and transformers, which the app itself does not. They go
# into a throwaway environment, with the download beside it, and both are removed.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/_config.sh

force="" args=""
for arg in "$@"; do
  case "$arg" in
    --force) force=1 ;;
    *)       args="$args $arg" ;;
  esac
done

out="$(configured_data_dir)/translation"
todo=""
for lang in ${args:-$(configured_langs)}; do
  case "$lang" in fr|ru|it) ;; *) echo "$lang: no translation model"; continue ;; esac
  if [ -z "$force" ] && [ -f "$out/$lang-en/model.bin" ]; then
    echo "$lang: translation model already there — skipping (--force to redo)"
  else
    todo="$todo $lang"
  fi
done
[ -n "$todo" ] || exit 0

tmp=$(mktemp -d)
trap 'rm -rf -- "${tmp:?}"' EXIT
export HF_HOME="$tmp/hf"
uv venv -q --python 3.12 "$tmp/venv"
# CPU torch: the default wheel brings gigabytes of GPU libraries.
uv pip install -q --no-cache --python "$tmp/venv/bin/python" --torch-backend cpu \
  torch transformers sentencepiece ctranslate2

mkdir -p "$out"
for lang in $todo; do
  echo "$lang: fetching and converting…"
  "$tmp/venv/bin/python" - "Helsinki-NLP/opus-mt-$lang-en" "$tmp/$lang-en" <<'PY'
import sys

from ctranslate2.converters import TransformersConverter

converter = TransformersConverter(sys.argv[1], copy_files=["source.spm", "target.spm"])
converter.convert(sys.argv[2], quantization="int8")
PY
  rm -rf -- "${out:?}/${lang:?}-en"
  mv "$tmp/$lang-en" "$out/$lang-en"
done
