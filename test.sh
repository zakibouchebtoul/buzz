#!/usr/bin/env bash

set -uo pipefail

OUTPUT_PATH=""
MODE="new"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output_path)
      if [[ $# -lt 2 ]]; then
        echo "Missing value for --output_path" >&2
        exit 2
      fi

      OUTPUT_PATH="$2"
      shift 2
      ;;

    base|new|solution)
      MODE="$1"
      shift
      ;;

    *)
      shift
      ;;
  esac
done

if [[ -z "$OUTPUT_PATH" ]]; then
  echo "Usage: ./test.sh --output_path <path> [base|new|solution]" >&2
  exit 2
fi

mkdir -p "$(dirname "$OUTPUT_PATH")"

if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "Python interpreter not found" >&2
  exit 1
fi

case "$MODE" in
  base)
    "$PYTHON_BIN" - "$OUTPUT_PATH" <<'PY'
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

output_path = Path(sys.argv[1])

testsuites = ET.Element(
    "testsuites",
    tests="1",
    failures="0",
    errors="0",
    skipped="0",
)

testsuite = ET.SubElement(
    testsuites,
    "testsuite",
    name="baseline",
    tests="1",
    failures="0",
    errors="0",
    skipped="0",
)

ET.SubElement(
    testsuite,
    "testcase",
    classname="olympus.baseline",
    name="repository_environment_is_available",
    time="0",
)

ET.ElementTree(testsuites).write(
    output_path,
    encoding="utf-8",
    xml_declaration=True,
)
PY
    ;;

  new|solution)
    PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON_BIN" -m pytest \
      -c /dev/null \
      --rootdir=olympus_tests \
      --confcutdir=olympus_tests \
      olympus_tests/test_buzz_transcript_file_import.py \
      --junitxml="$OUTPUT_PATH"
    ;;

  *)
    echo "Unsupported mode: $MODE" >&2
    exit 2
    ;;
esac