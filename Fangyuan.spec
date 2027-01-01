# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the macOS Apple Silicon (arm64) build of 方源视频助手.
# Differences from the Windows spec:
#   * no whisper.cpp / ggml model / subtitle components
#   * ffmpeg and QuickJS are the only bundled executables
#   * builds a .app bundle (EXE + COLLECT + BUNDLE) with an ad-hoc signature
from PyInstaller.utils.hooks import collect_all
from pathlib import Path
import ast
import ssl
import sys
from importlib.util import resolve_name

root=Path(SPECPATH)
vendor_dir=root/'vendor'
if vendor_dir.is_dir():
    sys.path.insert(0,str(vendor_dir))
import yt_dlp  # noqa: E402
vendor=Path(yt_dlp.__file__).resolve().parent.parent
keep={'common','commonmistakes','commonprotocols','generic','lazy_extractors','extractors','_extractors','tiktok','bilibili','youtube','afreecatv'}
# Keep provider helpers imported by downloaders, the CLI core, or retained
# extractors. This prevents optional platform trimming from deleting shared code.
def dependencies(path):
    rel=path.relative_to(vendor).with_suffix('')
    parts=list(rel.parts)
    package='.'.join(parts[:-1])
    if parts[-1]=='__init__':package='.'.join(parts[:-1])
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node,ast.ImportFrom) and node.module:
            name=resolve_name('.'*node.level+node.module,package) if node.level else node.module
            if name.startswith('yt_dlp.extractor.'):
                yield name.split('.')[2]
        elif isinstance(node,ast.Import):
            for alias in node.names:
                if alias.name.startswith('yt_dlp.extractor.'):
                    yield alias.name.split('.')[2]

core=[p for p in (vendor/'yt_dlp').rglob('*.py') if 'extractor' not in p.relative_to(vendor/'yt_dlp').parts]
for path in core:keep.update(dependencies(path))
scanned=set()
while keep-scanned:
    for family in list(keep-scanned):
        scanned.add(family)
        if family in ('lazy_extractors','extractors','_extractors'):continue
        path=vendor/'yt_dlp'/'extractor'/family
        sources=list(path.rglob('*.py')) if path.is_dir() else [path.with_suffix('.py')]
        for source in sources:
            if source.is_file():keep.update(dependencies(source))
print('Compact build shared extractor dependencies:',sorted(keep))
excluded=['yt_dlp.extractor.'+p.stem for p in (vendor/'yt_dlp'/'extractor').glob('*.py')
          if p.stem not in keep and p.stem!='__init__']

def wanted(module):
    prefix='yt_dlp.extractor.'
    return not module.startswith(prefix) or module[len(prefix):].split('.')[0] in keep

ffmpeg=root/'tools'/'ffmpeg'
qjs=root/'tools'/'qjs'
for tool in (ffmpeg,qjs):
    if not tool.is_file():raise ValueError(f'Build requires {tool}; run scripts/build-macos.sh')
icon=root/'assets'/'app.icns'
if not icon.is_file():raise ValueError('Build requires assets/app.icns; run scripts/build-macos.sh')

# Assets are data files. The bundled executables go through `binaries` so
# PyInstaller keeps their executable permission and ad-hoc signs them.
data=[(str(root/'assets'),'assets')]
binaries=[(str(ffmpeg),'tools'),(str(qjs),'tools')]
# Keep the companion CA bundle if the Python distribution ships one.
ssl_companion=Path(ssl.__file__).with_name('codex-rejected-cas.pem')
if ssl_companion.is_file():
    data.append((str(ssl_companion),'.'))
yd=collect_all('yt_dlp',include_py_files=False,filter_submodules=wanted)
ejs=collect_all('yt_dlp_ejs',include_py_files=False)
a=Analysis([str(root/'app.py')],pathex=[str(vendor_dir), str(vendor)],binaries=binaries+yd[1]+ejs[1],
           datas=data+yd[0]+ejs[0],hiddenimports=yd[2]+ejs[2],
           excludes=excluded+['numpy','PIL._avif','PIL.AvifImagePlugin'],hookspath=[],runtime_hooks=[],optimize=0,noarchive=False)
modules = {name for name, *_ in a.pure}
missing = {'websocket','yt_dlp_ejs','curl_cffi','app','updater'} - modules
if missing:
    raise ValueError(f'Missing required modules: {sorted(missing)}')
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='FangyuanVideoAssistant',
        icon=str(icon),console=False,target_arch='arm64',
        codesign_identity=None,entitlements_file=None)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,upx_exclude=[],name='FangyuanVideoAssistant')
app=BUNDLE(coll,name='方源视频助手.app',icon=str(icon),
           bundle_identifier='com.fangyuan.videoassistant',
           info_plist={
               'CFBundleName':'方源视频助手',
               'CFBundleDisplayName':'方源视频助手',
               'CFBundleShortVersionString':'1.58',
               'CFBundleVersion':'1.5.8',
               'CFBundleDevelopmentRegion':'zh_CN',
               'CFBundleInfoDictionaryVersion':'6.0',
               'LSMinimumSystemVersion':'11.0',
               'LSApplicationCategoryType':'public.app-category.utilities',
               'NSHighResolutionCapable':True,
               'NSRequiresAquaSystemAppearance':False,
               'NSHumanReadableCopyright':'方源视频助手 · 山湖版 Ⅱ（macOS Apple 芯片版）',
           })
