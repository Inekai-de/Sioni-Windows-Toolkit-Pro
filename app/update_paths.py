"""One definition for the two Windows Update cache destinations."""
import ctypes
import ntpath
import os

RELATIVE = ('SoftwareDistribution', r'System32\catroot2')


def windows_directory():
    if os.name != 'nt':
        return os.environ.get('SystemRoot', r'C:\Windows')
    buf = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, len(buf))
    if not 0 < size < len(buf):
        raise OSError('GetSystemWindowsDirectoryW')
    return buf.value


def resolve(root):
    root = ntpath.normpath(root)
    if (len(root) <= 3 or root[1:3] != ':\\' or not root[0].isalpha()
            or any(c in root for c in '%!"<>|\r\n')):
        raise ValueError('Windows directory')
    return tuple(ntpath.join(root, item) for item in RELATIVE)


def cache_commands(root):
    return {f'ren "{path}" {ntpath.basename(path)}.old': (path, path + '.old')
            for path in resolve(root)}


try:
    CACHE = cache_commands(windows_directory())
except (OSError, ValueError):
    # Keep diagnostics available when Windows cannot identify the active system.
    CACHE = {f'ren "%SystemRoot%\\{name}" {ntpath.basename(name)}.old': None for name in RELATIVE}


def validate_cache():
    root = windows_directory()
    if ntpath.normcase(root) != ntpath.normcase(os.environ.get('SystemRoot', '')):
        raise ValueError('SystemRoot')
    if cache_commands(root) != CACHE:
        raise ValueError('Windows directory changed')
    for src, dst in CACHE.values():
        for path in (src, dst, ntpath.dirname(src)):
            if os.path.islink(path) or getattr(os.path, 'isjunction', lambda _: False)(path):
                raise ValueError('Cache redirected')
        if not (os.path.isdir(src) or os.path.isdir(dst)):
            raise ValueError('Cache missing')
