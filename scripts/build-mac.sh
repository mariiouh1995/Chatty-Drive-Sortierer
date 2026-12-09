#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${ABLAGE_BUILD_PYTHON:-.build-venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
  python3 -m venv .build-venv
  .build-venv/bin/python -m pip install -r requirements-build.txt
fi
mkdir -p build
swiftc -O macos/NativeUpload.swift scripts/native-upload-test.swift -o build/native-upload-test
export NATIVE_UPLOAD_TEST_BINARY="$PWD/build/native-upload-test"
if command -v node >/dev/null 2>&1; then node scripts/test-upload-queue.cjs; node scripts/test-review.cjs; fi
"$PYTHON" -m unittest discover -s . -p 'test_*.py'
"$PYTHON" -m PyInstaller --noconfirm --clean --onedir --name ablage-server --add-data 'web:web' --hidden-import analyze_content --collect-all pymupdf server.py
PACKAGE_DIR=$(mktemp -d /private/tmp/ablage-build.XXXXXX)
trap 'rm -rf "$PACKAGE_DIR"' EXIT
APP="$PACKAGE_DIR/Ablage.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp macos/Info.plist "$APP/Contents/Info.plist"
ditto --noextattr --norsrc dist/ablage-server "$APP/Contents/Resources/backend"
swiftc -O -framework AppKit -framework WebKit macos/Ablage.swift macos/NativeUpload.swift -o "$APP/Contents/MacOS/Ablage"
if [ -f macos/Ablage.icns ]; then cp macos/Ablage.icns "$APP/Contents/Resources/"; fi
/usr/bin/xattr -d com.apple.FinderInfo "$APP/Contents/Resources/backend/_internal/Python3.framework" 2>/dev/null || true
/usr/bin/xattr -d com.apple.FinderInfo "$APP" 2>/dev/null || true
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
"$PYTHON" scripts/smoke-packaged.py "$APP/Contents/Resources/backend/ablage-server"
ditto -c -k --sequesterRsrc --keepParent "$APP" dist/Ablage-Apple-Silicon.zip
ditto --noextattr --norsrc "$APP" dist/Ablage.app
printf '\nFertig: %s/dist/Ablage.app\n' "$PWD"
