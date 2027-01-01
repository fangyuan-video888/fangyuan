#!/bin/bash
# Build 方源视频助手.app (macOS / Apple Silicon arm64, ad-hoc signed, no Apple Developer ID).
#
# Run on a real arm64 Mac or on a GitHub Actions "macos-26" / "macos-15" runner (both arm64):
#     PYTHON=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 bash scripts/build-macos.sh
#
# Stages: Python/Tk check -> venv + pip -> download ffmpeg & QuickJS -> .icns -> PyInstaller
#         -> ad-hoc codesign -> --check-runtime GUI smoke test -> --check-audio MP3 test
#         -> zip (ditto) + dmg -> re-test the extracted zip -> update-mac.json + SHA256SUMS.txt
#
# Outputs in dist/:
#     FangyuanVideoAssistant-mac-arm64.zip   (for the in-app updater and manual download)
#     FangyuanVideoAssistant-mac-arm64.dmg   (optional drag-to-install image, when hdiutil works)
#     update-mac.json                        (macOS-only update manifest)
#     SHA256SUMS.txt, THIRD_PARTY_LICENSES.txt
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export LANG=en_US.UTF-8
export LC_ALL=en_US.UTF-8
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

FFMPEG_URL="${FFMPEG_URL:-https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/ffmpeg-darwin-arm64.gz}"
QJS_URL="${QJS_URL:-https://github.com/quickjs-ng/quickjs/releases/download/v0.19.0/qjs-darwin-arm64}"
REPO="${GITHUB_REPOSITORY:-fangyuan-video888/fangyuan}"
RELEASE_TAG="${RELEASE_TAG:-}"
APP_NAME_CN="方源视频助手"
APP_BUNDLE="dist/${APP_NAME_CN}.app"
ZIP_NAME="FangyuanVideoAssistant-mac-arm64.zip"
DMG_NAME="FangyuanVideoAssistant-mac-arm64.dmg"
BIN_REL="Contents/MacOS/FangyuanVideoAssistant"

log() { printf '\n==> %s\n' "$*"; }
fail() { printf '\n[build-macos] ERROR: %s\n' "$*" >&2; exit 1; }

EXPECTED_VERSION="$(sed -n "s/^VERSION *= *'\([^']*\)'.*/\1/p" updater.py | head -1)"
[ -n "$EXPECTED_VERSION" ] || fail "无法从 updater.py 读取内部版本号。"

log "1/12 Checking the build host"
[ "$(uname -s)" = "Darwin" ] || fail "此脚本必须在 macOS 上运行（当前：$(uname -s)）。"
[ "$(uname -m)" = "arm64" ] || fail "需要 Apple 芯片（arm64）环境，当前架构：$(uname -m)。"
if ! xcode-select -p >/dev/null 2>&1; then
  fail "缺少 Xcode Command Line Tools，请先运行：xcode-select --install"
fi
for tool in curl gzip sips iconutil codesign ditto hdiutil shasum lipo file; do
  command -v "$tool" >/dev/null 2>&1 || fail "缺少 macOS 自带工具：$tool"
done
sw_vers || true
df -h / | tail -1 || true

log "2/12 Locating Python 3.12 with tkinter"
if [ -z "${PYTHON:-}" ]; then
  for candidate in \
      "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12" \
      "$(command -v python3.12 2>/dev/null || true)" \
      "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
      PYTHON="$candidate"
      break
    fi
  done
fi
[ -n "${PYTHON:-}" ] && [ -x "$PYTHON" ] || fail "未找到 Python。请安装 python.org 的 Python 3.12（自带 Tk），或设置 PYTHON=/path/to/python3.12。"
"$PYTHON" --version
"$PYTHON" - <<'PY'
import sys, platform
if sys.version_info[:2] != (3, 12):
    raise SystemExit('需要 Python 3.12，当前为 %s；请使用 python.org 的 python-3.12.10-macos11.pkg。' % sys.version.split()[0])
if platform.machine() != 'arm64':
    raise SystemExit('Python 解释器不是 arm64（%s）。' % platform.machine())
import tkinter
root = tkinter.Tk()
root.withdraw()
root.update_idletasks()
print('Tk OK:', tkinter.TkVersion, '| Tcl:', tkinter.TclVersion, '| Python:', sys.version.split()[0])
root.destroy()
PY

log "3/12 Creating the build virtual environment (.venv-build)"
VENV="$ROOT/.venv-build"
"$PYTHON" -m venv --clear "$VENV"
VPY="$VENV/bin/python"
"$VPY" -m pip install --disable-pip-version-check --quiet --upgrade pip wheel
"$VPY" -m pip install --disable-pip-version-check -r requirements.txt
"$VPY" -m pip list --format=columns
"$VPY" - <<'PY'
import tkinter, yt_dlp, yt_dlp_ejs, curl_cffi, PIL, websocket, PyInstaller
print('Dependencies OK | yt-dlp', yt_dlp.version.__version__, '| PyInstaller', PyInstaller.__version__, '| Pillow', PIL.__version__)
PY

log "4/12 Downloading ffmpeg (static arm64 build) and QuickJS-ng"
mkdir -p build tools assets
for blocked in tools/whisper tools/models tools/whisper-cli tools/whisper-cli.exe assets/models; do
  [ ! -e "$blocked" ] || fail "macOS 版不应包含语音识别组件：$blocked（请删除后重试）。"
done
fetch() { # <url> <dest>
  local url="$1" dest="$2" part="$2.part"
  rm -f "$part"
  curl -fL --retry 5 --retry-delay 2 --retry-all-errors --connect-timeout 20 --max-time 900 -o "$part" "$url" \
    || { rm -f "$part"; fail "下载失败：$url"; }
  mv -f "$part" "$dest"
}

fetch "$FFMPEG_URL" build/ffmpeg.gz
rm -f tools/ffmpeg
gzip -dc build/ffmpeg.gz > tools/ffmpeg.part
mv -f tools/ffmpeg.part tools/ffmpeg
chmod 755 tools/ffmpeg
rm -f build/ffmpeg.gz
file tools/ffmpeg
lipo -archs tools/ffmpeg 2>/dev/null | grep -qw arm64 || fail "下载的 ffmpeg 不是 arm64 可执行文件。"
tools/ffmpeg -hide_banner -version | head -3 || true
ENCODERS="$(tools/ffmpeg -hide_banner -encoders 2>/dev/null || true)"
for enc in libmp3lame mpeg4 aac; do
  printf '%s\n' "$ENCODERS" | grep -Eq " [A-Z.]{6} +${enc}( |$)" \
    || fail "ffmpeg 缺少必需的编码器 ${enc}；可设置 FFMPEG_URL 指向包含 libmp3lame 的 arm64 静态构建。"
done
printf '%s\n' "$ENCODERS" | grep -E " (libmp3lame|mpeg4|aac) " | head -5 || true

rm -f tools/qjs
fetch "$QJS_URL" build/qjs
file build/qjs
lipo -archs build/qjs 2>/dev/null | grep -qw arm64 || fail "下载的 qjs 不是 arm64 可执行文件。"
chmod 755 build/qjs
QJS_OUT="$(build/qjs -e 'print(1+1)' 2>&1)" || fail "qjs 无法在本机运行（退出码 $?）：${QJS_OUT:-空}"
[ "$QJS_OUT" = "2" ] || fail "qjs 自检失败（输出：${QJS_OUT:-空}）。"
mv -f build/qjs tools/qjs
rm -rf tools/__pycache__

log "5/12 Generating assets/app.icns from assets/app.png"
ICONSET="$ROOT/build/AppIcon.iconset"
rm -rf "$ICONSET"
mkdir -p "$ICONSET"
for spec in "16 16x16" "32 16x16@2x" "32 32x32" "64 32x32@2x" "128 128x128" "256 128x128@2x" "256 256x256" "512 256x256@2x" "512 512x512" "1024 512x512@2x"; do
  set -- $spec
  sips -z "$1" "$1" assets/app.png --out "$ICONSET/icon_$2.png" >/dev/null \
    || fail "sips 生成图标尺寸失败：$spec"
done
rm -f assets/app.icns
iconutil -c icns "$ICONSET" -o assets/app.icns
[ -s assets/app.icns ] || fail "生成 app.icns 失败。"

log "6/12 Building the .app bundle with PyInstaller"
rm -rf build/pyinstaller dist
mkdir -p dist
"$VPY" -m PyInstaller --noconfirm --clean --distpath "$ROOT/dist" --workpath "$ROOT/build/pyinstaller" --specpath "$ROOT" Fangyuan.spec
[ -d "$APP_BUNDLE" ] || fail "PyInstaller 未生成 ${APP_BUNDLE}。"
APP_BIN="$APP_BUNDLE/$BIN_REL"
[ -x "$APP_BIN" ] || fail "找不到可执行文件 ${APP_BIN}。"
file "$APP_BIN"
lipo -archs "$APP_BIN"
lipo -archs "$APP_BIN" | grep -qw arm64 || fail "主程序不是 arm64 架构。"
if find "$APP_BUNDLE" -iname '*whisper*' -o -iname 'ggml*.bin' | grep -q .; then
  fail "应用包内出现语音识别组件，macOS 版不应包含字幕识别。"
fi

log "7/12 Ad-hoc signing"
codesign --force --deep --sign - --timestamp=none "$APP_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"

run_check_runtime() { # <bundle path> <report dir>
  local bundle="$1" dir="$2"
  rm -rf "$dir"
  mkdir -p "$dir"
  local ok=0
  FANGYUAN_CHECK_DIR="$dir" PYINSTALLER_RESET_ENVIRONMENT=1 "$bundle/$BIN_REL" --check-runtime || ok=$?
  [ -f "$dir/runtime-check.json" ] || fail "自检没有生成 runtime-check.json（退出码 $ok）。"
  "$VPY" - "$dir/runtime-check.json" "$ok" "$EXPECTED_VERSION" <<'PY'
import json, sys
report = json.load(open(sys.argv[1], encoding='utf-8'))
print(json.dumps(report, ensure_ascii=False)[:3000])
assert sys.argv[2] == '0', '进程退出码 %s 表示自检失败' % sys.argv[2]
assert report.get('ok') is True, 'runtime-check.json 未通过'
assert report.get('update_version') == sys.argv[3], '自检版本号不符：%r' % report.get('update_version')
print('runtime self-check OK | version', report.get('version'), '| extractors', report.get('extractors'))
PY
}

log "8/12 Running the packaged self-test (--check-runtime: imports, tools, assets, GUI smoke)"
run_check_runtime "$APP_BUNDLE" "$ROOT/build/check"

log "9/12 Running the packaged MP3 self-test (--check-audio)"
SELFTEST="$ROOT/build/selftest"
rm -rf "$SELFTEST"
mkdir -p "$SELFTEST/out"
tools/ffmpeg -nostdin -v error -y -f lavfi -i "testsrc=duration=2:size=160x120:rate=10" \
  -f lavfi -i "sine=frequency=440:duration=2" -c:v mpeg4 -q:v 25 -c:a aac -b:a 64k -shortest "$SELFTEST/source.mp4"
tools/ffmpeg -nostdin -v error -y -f lavfi -i "testsrc=duration=1:size=160x120:rate=10" \
  -c:v mpeg4 -q:v 25 -an "$SELFTEST/silent.mp4"
[ -s "$SELFTEST/source.mp4" ] && [ -s "$SELFTEST/silent.mp4" ] || fail "生成音视频自检样本失败。"
AUDIO_OK=0
FANGYUAN_CHECK_DIR="$ROOT/build/check" PYINSTALLER_RESET_ENVIRONMENT=1 "$APP_BIN" --check-audio \
  "$SELFTEST/source.mp4" "$SELFTEST/silent.mp4" "$SELFTEST/out" || AUDIO_OK=$?
[ -f "$ROOT/build/check/audio-check.json" ] || fail "音频自检没有生成 audio-check.json（退出码 $AUDIO_OK）。"
"$VPY" - "$ROOT/build/check/audio-check.json" "$AUDIO_OK" <<'PY'
import json, sys
report = json.load(open(sys.argv[1], encoding='utf-8'))
print(json.dumps(report, ensure_ascii=False)[:2000])
assert sys.argv[2] == '0' and report.get('ok') is True, '音频自检失败'
print('audio self-check OK | mp3 bytes', report.get('mp3_bytes'))
PY
[ -s "$SELFTEST/out/音轨.mp3" ] || fail "音频自检未生成 音轨.mp3。"

log "10/12 Packing the zip (ditto) and dmg"
rm -f "dist/$ZIP_NAME" "dist/$DMG_NAME" dist/update-mac.json dist/SHA256SUMS.txt
(cd dist && /usr/bin/ditto -c -k --keepParent "${APP_NAME_CN}.app" "$ZIP_NAME")
[ -s "dist/$ZIP_NAME" ] || fail "生成 zip 失败。"
if command -v hdiutil >/dev/null 2>&1; then
  hdiutil create -volname "$APP_NAME_CN" -srcfolder "$APP_BUNDLE" -ov -format UDZO -quiet "dist/$DMG_NAME" \
    || { rm -f "dist/$DMG_NAME"; echo "[build-macos] WARNING: 生成 dmg 失败，已跳过（zip 仍可用）。"; }
fi

log "11/12 Re-testing the exact zip artifact that users will download"
ZIPCHECK="$ROOT/build/zip-check"
rm -rf "$ZIPCHECK"
mkdir -p "$ZIPCHECK"
/usr/bin/ditto -x -k "dist/$ZIP_NAME" "$ZIPCHECK"
[ -x "$ZIPCHECK/${APP_NAME_CN}.app/$BIN_REL" ] || fail "解压后的 zip 缺少主程序。"
codesign --verify --deep --strict --verbose=2 "$ZIPCHECK/${APP_NAME_CN}.app"
run_check_runtime "$ZIPCHECK/${APP_NAME_CN}.app" "$ROOT/build/check-zip"

log "12/12 Writing update-mac.json, SHA256SUMS.txt and copying licenses"
cp -f THIRD_PARTY_LICENSES.txt dist/THIRD_PARTY_LICENSES.txt
MANIFEST_ARGS=(--zip "dist/$ZIP_NAME" --output dist/update-mac.json --repo "$REPO")
if [ -n "$RELEASE_TAG" ]; then MANIFEST_ARGS+=(--tag "$RELEASE_TAG"); fi
"$VPY" scripts/make_update_manifest.py "${MANIFEST_ARGS[@]}"
"$VPY" scripts/make_update_manifest.py "${MANIFEST_ARGS[@]}" --verify >/dev/null
(
  cd dist
  : > SHA256SUMS.txt
  for file in "$ZIP_NAME" "$DMG_NAME" update-mac.json THIRD_PARTY_LICENSES.txt; do
    if [ -f "$file" ]; then shasum -a 256 "$file" >> SHA256SUMS.txt; fi
  done
)

log "Build finished"
echo "Bundle : $APP_BUNDLE"
du -sh "$APP_BUNDLE" dist/* 2>/dev/null || true
echo "Self-check reports: build/check/runtime-check.json, build/check/audio-check.json, build/check-zip/runtime-check.json"
echo "Next: upload dist/update-mac.json, dist/$ZIP_NAME (and optionally dist/$DMG_NAME) to the GitHub Release; see README-mac.md."
