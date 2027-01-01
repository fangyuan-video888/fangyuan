#!/usr/bin/env python3
"""Create (or verify) dist/update-mac.json for the macOS Apple Silicon release.

The manifest is consumed by updater.py (in-app online update) and update_ui.py:
    version, display_version, download_url, sha256, notes, sections{修复问题,新增功能,优化改进}
plus informational macOS fields (architectures, min_system, bundle_id).

Usage:
    python scripts/make_update_manifest.py --zip dist/FangyuanVideoAssistant-mac-arm64.zip \
        --output dist/update-mac.json [--repo fangyuan-video888/fangyuan] [--tag v1.58]
    python scripts/make_update_manifest.py --verify --zip ... --output dist/update-mac.json
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_versions(updater=ROOT / 'updater.py'):
    text = Path(updater).read_text(encoding='utf-8')
    version = re.search(r"^VERSION\s*=\s*['\"]([0-9.]+)['\"]", text, re.M)
    display = re.search(r"^DISPLAY_VERSION\s*=\s*['\"]([0-9.]+)['\"]", text, re.M)
    zip_name = re.search(r"^ZIP_NAME\s*=\s*f?['\"]([^'\"]+)['\"]", text, re.M)
    app_name = re.search(r"^APP_NAME\s*=\s*['\"]([^'\"]+)['\"]",
                         (ROOT / 'platform_utils.py').read_text(encoding='utf-8'), re.M)
    if not (version and display and zip_name and app_name):
        raise SystemExit('无法从 updater.py 读取版本号或压缩包名称。')
    resolved_zip = zip_name.group(1).replace('{APP_NAME}', app_name.group(1))
    return version.group(1), display.group(1), resolved_zip


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def first_entry(changelog):
    """Return (version_line, body_lines) of the first entry in assets/changelog.txt."""
    lines = Path(changelog).read_text(encoding='utf-8-sig').splitlines()
    index = next((i for i, line in enumerate(lines)
                  if line.strip() and not line.startswith('方源视频助手')), None)
    if index is None:
        raise SystemExit('更新日志为空，无法生成更新说明。')
    heading = lines[index].strip()
    body = []
    for line in lines[index + 1:]:
        if not line.strip():
            break
        body.append(line.strip())
    return heading, body


def classify(lines):
    sections = {'修复问题': [], '新增功能': [], '优化改进': []}
    for line in lines:
        if re.search(r'修复|解决|修正', line):
            sections['修复问题'].append(line)
        elif re.search(r'自动|记住|沿用|优化|改进|提升|更快|更小|不再|移除', line):
            sections['优化改进'].append(line)
        else:
            sections['新增功能'].append(line)
    return {name: '\n'.join(rows) for name, rows in sections.items() if rows}


def build_manifest(args):
    version, display, zip_name = read_versions()
    archive = Path(args.zip)
    if not archive.is_file():
        raise SystemExit(f'找不到压缩包：{archive}')
    if archive.name != zip_name:
        raise SystemExit(f'压缩包名称应为 {zip_name}，实际为 {archive.name}（需与 updater.ZIP_NAME 一致）。')
    heading, body = first_entry(args.changelog)
    if heading.split()[0] != display:
        raise SystemExit(f'更新日志首条版本 {heading.split()[0]} 与 DISPLAY_VERSION {display} 不一致。')
    if not body:
        raise SystemExit('更新日志首条没有说明文字。')
    tag = args.tag or f'v{display}'
    repo = args.repo.strip('/')
    manifest = {
        'version': version,
        'display_version': display,
        'download_url': f'https://github.com/{repo}/releases/download/{tag}/{zip_name}',
        'sha256': sha256_file(archive),
        'notes': '\n'.join(body),
        'sections': classify(body),
        'architectures': ['arm64'],
        'min_system': '11.0',
        'bundle_id': 'com.fangyuan.videoassistant',
        'bundle_name': '方源视频助手.app',
    }
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--zip', required=True, help='FangyuanVideoAssistant-mac-arm64.zip')
    parser.add_argument('--output', default=str(ROOT / 'dist' / 'update-mac.json'))
    parser.add_argument('--repo', default='fangyuan-video888/fangyuan', help='GitHub owner/repo holding the release')
    parser.add_argument('--tag', default='', help='Release tag; default v<display_version>')
    parser.add_argument('--changelog', default=str(ROOT / 'assets' / 'changelog.txt'))
    parser.add_argument('--verify', action='store_true', help='Only verify an existing manifest matches the zip')
    args = parser.parse_args()

    manifest = build_manifest(args)
    output = Path(args.output)
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'

    if args.verify:
        if not output.is_file():
            raise SystemExit(f'找不到更新清单：{output}')
        existing = json.loads(output.read_text(encoding='utf-8-sig'))
        for key in ('version', 'display_version', 'download_url', 'sha256'):
            if existing.get(key) != manifest[key]:
                raise SystemExit(f'更新清单字段 {key} 与构建产物不一致：{existing.get(key)!r} != {manifest[key]!r}')
        print(f'更新清单校验通过：{output}')
        print(f"  version={manifest['version']} display_version={manifest['display_version']}")
        print(f"  sha256={manifest['sha256']}")
        print(f"  download_url={manifest['download_url']}")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding='utf-8')
    print(f'已生成更新清单：{output}')
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
