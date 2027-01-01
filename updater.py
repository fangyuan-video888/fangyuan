import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import urllib.parse
from contextlib import contextmanager

from platform_utils import APP_NAME, IS_MAC, cache_dir, data_dir

VERSION = '1.5.8'
DISPLAY_VERSION = '1.58'
ZIP_NAME = f'{APP_NAME}-mac-arm64.zip'
APP_BUNDLE_NAME = '方源视频助手.app'


@contextmanager
def update_connection(url, headers, transport):
    https_url(url)
    if transport == 'urllib':
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=15) as response:
            if urllib.parse.urlparse(response.geturl()).scheme != 'https':
                raise ValueError('更新链接跳转到不安全的地址，已停止。')
            def chunks():
                read = getattr(response, 'read1', response.read)
                while block := read(256 * 1024):
                    yield block
            yield response.headers, chunks()
    else:
        from curl_cffi import requests
        # Honor the system proxy configuration, same as urllib.
        proxy = urllib.request.getproxies().get('https')
        with requests.Session(impersonate='chrome', verify=True) as session:
            response = session.get(url, headers=headers, stream=True, timeout=(15, 30), proxy=proxy)
            try:
                response.raise_for_status()
                if urllib.parse.urlparse(response.url).scheme != 'https':
                    raise ValueError('更新链接跳转到不安全的地址，已停止。')
                yield response.headers, response.iter_content(chunk_size=256 * 1024)
            finally:
                response.close()


def network_error(exc):
    return ValueError('无法连接 GitHub 更新服务器，已尝试重试和备用连接。\n'
                      '请稍后重试，或到发布页面手动下载；旧程序未被替换。\n'
                      'https://github.com/fangyuan-video888/fangyuan/releases/latest\n'
                      '连接详情：' + str(exc)[:220])


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise ValueError('更新版本号必须为数字形式，例如 1.2.0。')
    return tuple(map(int, value.split('.')))


def https_url(value):
    if not isinstance(value, str):
        raise ValueError('更新链接无效。')
    parts = urllib.parse.urlparse(value)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('更新链接必须使用 HTTPS。')
    return value


def app_directory():
    return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent


def app_bundle():
    """The .app bundle that contains the running executable (frozen builds only)."""
    return Path(sys.executable).resolve().parents[2]


def update_url():
    config = app_directory() / 'update_config.json'
    if not config.exists():
        config = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'assets' / 'update_config.json'
    value = json.loads(config.read_text(encoding='utf-8-sig')).get('manifest_url', '')
    if not value:
        raise ValueError('尚未配置 GitHub 更新仓库。发布者配置更新地址后，即可在线检查更新。')
    return https_url(value)


def check_update():
    url = update_url()
    headers = {'User-Agent': 'FangyuanVideoAssistant/' + VERSION, 'Accept': 'application/json', 'Cache-Control': 'no-cache'}
    for transport in ('urllib', 'curl', 'curl'):
        try:
            with update_connection(url, headers, transport) as (_, chunks):
                data = bytearray()
                for block in chunks:
                    data.extend(block)
                    if len(data) > 256 * 1024:
                        raise ValueError('更新信息过大。')
            break
        except ValueError:
            raise
        except Exception as exc:
            last_error = exc
    else:
        raise network_error(last_error) from last_error
    manifest = json.loads(data.decode('utf-8-sig'))
    version_tuple(manifest.get('version'))
    https_url(manifest.get('download_url'))
    if not re.fullmatch(r'[a-fA-F0-9]{64}', str(manifest.get('sha256', ''))):
        raise ValueError('更新缺少有效 SHA-256 校验值。')
    return manifest if version_tuple(manifest['version']) > version_tuple(VERSION) else None


def updates_directory():
    folder = cache_dir() / 'Updates'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def download_update(manifest, cancelled, progress):
    if not getattr(sys, 'frozen', False) or not IS_MAC:
        raise ValueError('自动安装需要在打包后的 macOS 应用中使用。')
    expected_hash = str(manifest.get('sha256', '')).lower()
    if not re.fullmatch(r'[a-f0-9]{64}', expected_hash):
        raise ValueError('更新缺少有效 SHA-256 校验值。')
    # The hash identifies this exact release, so a restart may resume the same file.
    staging = updates_directory() / ('.fangyuan-update-' + expected_hash[:24] + '.zip')
    url = https_url(manifest['download_url'])
    base_headers = {'User-Agent': 'FangyuanVideoAssistant/' + VERSION, 'Accept-Encoding': 'identity'}
    started = time.monotonic()
    transferred = 0
    notified = 0
    preserve_partial = True
    try:
        for attempt, transport in enumerate(('urllib', 'curl', 'curl'), 1):
            if cancelled.is_set():
                raise ValueError('已取消更新。')
            offset = staging.stat().st_size if staging.exists() else 0
            if offset > 600 * 1024 * 1024:
                preserve_partial = False
                raise ValueError('更新文件过大。')
            if offset:
                with staging.open('rb') as cached:
                    if hashlib.file_digest(cached, 'sha256').hexdigest() == expected_hash:
                        progress(100, '更新文件已下载，正在校验…')
                        break
            headers = dict(base_headers)
            if offset:
                headers['Range'] = f'bytes={offset}-'
            try:
                with update_connection(url, headers, transport) as (response_headers, chunks):
                    content_range = response_headers.get('Content-Range') or response_headers.get('content-range')
                    match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', str(content_range or ''))
                    size = int(response_headers.get('Content-Length') or response_headers.get('content-length') or 0)
                    append = False
                    if match:
                        begin, end, full = map(int, match.groups())
                        if begin != offset or end < begin or full <= end or (size and size != end-begin+1):
                            raise OSError('续传响应范围不正确，正在切换连接。')
                        size = full
                        append = bool(offset)
                    elif offset:
                        # Server ignored Range: replace the partial file rather than append it.
                        offset = 0
                    if size > 600 * 1024 * 1024:
                        preserve_partial = False
                        raise ValueError('更新文件过大。')
                    total = offset
                    with staging.open('ab' if append else 'wb') as output:
                        for block in chunks:
                            if cancelled.is_set():
                                raise ValueError('已取消更新，已保留进度，下次可继续下载。')
                            if not block:
                                continue
                            output.write(block)
                            total += len(block)
                            transferred += len(block)
                            if total > 600 * 1024 * 1024 or (size and total > size):
                                preserve_partial = False
                                raise ValueError('更新文件大小异常。')
                            now = time.monotonic()
                            if now-notified >= .25:
                                rate = transferred / max(now-started, .01)
                                eta = f'，约剩 {int((size-total)/rate)} 秒' if size and rate else ''
                                progress(total*100/size if size else 0,
                                         f'正在下载更新：{total/1048576:.1f} MB，{rate/1024:.0f} KB/s{eta}')
                                notified = now
                        if size and total != size:
                            raise OSError('更新下载连接提前中断。')
                break
            except ValueError:
                raise
            except Exception as exc:
                last_error = exc
                status = getattr(exc, 'code', None) or getattr(getattr(exc, 'response', None), 'status_code', None)
                if offset and status == 416:
                    staging.unlink(missing_ok=True)
                progress(0, f'连接中断，正在续传更新下载（{attempt}/3），已下载进度保留…')
        else:
            raise network_error(last_error) from last_error
        with staging.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if digest != expected_hash:
            preserve_partial = False
            raise ValueError('更新文件校验失败，未安装。')
        with staging.open('rb') as stream:
            if stream.read(4) != b'PK\x03\x04':
                preserve_partial = False
                raise ValueError('更新文件不是有效的 macOS 应用压缩包。')
        progress(100, '更新下载完成，校验通过。')
        return staging
    except Exception:
        if not preserve_partial:
            staging.unlink(missing_ok=True)
        raise


def unpacked_directory(staging):
    return Path(staging).parent / (Path(staging).stem.lstrip('.') + '-unpacked')


def unpack_update(staging):
    """Extract the verified zip with ditto so symlinks, permissions and signatures survive."""
    staging = Path(staging).resolve()
    root = unpacked_directory(staging)
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(['/usr/bin/ditto', '-x', '-k', str(staging), str(root)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    if result.returncode:
        shutil.rmtree(root, ignore_errors=True)
        raise ValueError('更新包解压失败：' + result.stderr.decode('utf-8', 'replace')[-300:])
    bundle = root / APP_BUNDLE_NAME
    executable = bundle / 'Contents' / 'MacOS' / APP_NAME
    if not bundle.is_dir() or not executable.is_file():
        shutil.rmtree(root, ignore_errors=True)
        raise ValueError('更新包内容不完整，未安装。')
    return bundle


def preflight(staging, manifest):
    """Unpack the update beside the cache, verify its code signature and run its self-test."""
    bundle = unpack_update(staging)
    executable = bundle / 'Contents' / 'MacOS' / APP_NAME
    try:
        if not os.access(executable, os.X_OK):
            raise ValueError('更新包中的可执行文件没有运行权限')
        check = subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(bundle)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        if check.returncode:
            raise ValueError('更新包签名校验失败')
        report_dir = updates_directory() / 'check'
        shutil.rmtree(report_dir, ignore_errors=True)
        report_dir.mkdir(parents=True, exist_ok=True)
        report = report_dir / 'runtime-check.json'
        started = time.time_ns()
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1', FANGYUAN_CHECK_DIR=str(report_dir))
        subprocess.run([str(executable), '--check-runtime'], check=True, timeout=120, env=env)
        result = json.loads(report.read_text(encoding='utf-8'))
        if (report.stat().st_mtime_ns < started or result.get('ok') is not True
                or result.get('update_version') != manifest['version']):
            raise ValueError('自检结果与更新版本不符')
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        shutil.rmtree(unpacked_directory(staging), ignore_errors=True)
        raise ValueError('新版启动自检失败，已保留当前版本。') from exc
    finally:
        shutil.rmtree(updates_directory() / 'check', ignore_errors=True)
    return bundle


INSTALL_SCRIPT = r'''#!/bin/bash
# Replace the running .app bundle after the old process exits; restore the backup if anything fails.
TARGET_APP="$1"
NEW_APP="$2"
STAGING="$3"
OLD_PID="$4"
LOG="$5"
exec >>"$LOG" 2>&1
echo "[$(date '+%Y-%m-%d %H:%M:%S')] update start pid=$OLD_PID"
for _ in $(seq 1 240); do
    kill -0 "$OLD_PID" 2>/dev/null || break
    sleep 0.25
done
if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "old process did not exit"
    exit 1
fi
if [ ! -d "$NEW_APP" ] || [ ! -x "$NEW_APP/Contents/MacOS/''' + APP_NAME + r'''" ]; then
    echo "new bundle missing"
    exit 1
fi
BACKUP="${TARGET_APP}.previous"
PARENT="$(dirname "$TARGET_APP")"
if [ ! -w "$PARENT" ]; then
    echo "no write permission for $PARENT"
    exit 1
fi
rm -rf "$BACKUP"
if ! mv "$TARGET_APP" "$BACKUP"; then
    echo "cannot move old bundle"
    exit 1
fi
if ! mv "$NEW_APP" "$TARGET_APP"; then
    echo "cannot move new bundle, restoring"
    mv "$BACKUP" "$TARGET_APP"
    exit 1
fi
if ! /usr/bin/open -n "$TARGET_APP"; then
    echo "cannot launch new bundle, restoring"
    rm -rf "$TARGET_APP"
    mv "$BACKUP" "$TARGET_APP"
    /usr/bin/open -n "$TARGET_APP"
    exit 1
fi
rm -rf "$BACKUP"
rm -rf "$(dirname "$STAGING")"/*-unpacked
rm -f "$STAGING"
echo "Update installed successfully"
'''


def install_update(staging, manifest, bundle=None):
    if not getattr(sys, 'frozen', False) or not IS_MAC:
        raise ValueError('自动安装需要在打包后的 macOS 应用中使用。')
    staging = Path(staging).resolve()
    target = app_bundle()
    if bundle is None:
        bundle = unpacked_directory(staging) / APP_BUNDLE_NAME
    bundle = Path(bundle).resolve()
    if not bundle.is_dir():
        raise ValueError('更新包尚未准备完成，请重试。')
    parent = target.parent
    if not os.access(parent, os.W_OK):
        raise ValueError(f'当前没有写入 {parent} 的权限。请将应用移动到“应用程序”文件夹后重试，或手动下载新版。')
    script = updates_directory() / 'install-update.sh'
    script.write_text(INSTALL_SCRIPT, encoding='utf-8')
    script.chmod(0o700)
    log = updates_directory() / 'update-install.log'
    kwargs = {}
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    subprocess.Popen(['/bin/bash', str(script), str(target), str(bundle), str(staging),
                      str(os.getpid()), str(log)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, close_fds=True, **kwargs)
