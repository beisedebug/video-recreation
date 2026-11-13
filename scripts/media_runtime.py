"""Optional local media paths; changes only the current process, never credentials."""
import json
import os
from pathlib import Path


def configure():
    config_path = Path(__file__).resolve().parents[1] / 'runtime.local.json'
    config = {}
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding='utf-8'))
        if not isinstance(config, dict) or set(config) - {'tool_dirs', 'rea_video', 'rea_home', 'rea_models'}:
            raise ValueError('runtime.local.json supports only tool_dirs, rea_video, rea_home and rea_models')
    directories = os.environ.get('VIDEO_RECREATION_TOOL_DIRS')
    directories = directories.split(os.pathsep) if directories else config.get('tool_dirs', [])
    if not isinstance(directories, list) or any(not isinstance(p, str) for p in directories):
        raise ValueError('tool_dirs must be an array of directory paths')
    ready = [str(Path(p).expanduser().resolve()) for p in directories if p and Path(p).expanduser().is_dir()]
    # Explicit task settings override the local file; prepend only for this process.
    paths = os.environ.get('PATH', '').split(os.pathsep)
    os.environ['PATH'] = os.pathsep.join(dict.fromkeys(ready + paths))
    executable = os.environ.get('VIDEO_RECREATION_REA_BIN') or config.get('rea_video')
    if executable and not isinstance(executable, str):
        raise ValueError('rea_video must be an executable path')
    cache = {}
    for key, variable in [('rea_home', 'REA_VIDEO_HOME'), ('rea_models', 'REA_VIDEO_MODELS')]:
        value = os.environ.get(variable) or config.get(key)
        if value:
            if not isinstance(value, str):
                raise ValueError(key + ' must be a directory path')
            cache[key] = str(Path(value).expanduser().resolve())
            os.environ[variable] = cache[key]
    return {'tool_dirs': ready, 'rea_video': executable, **cache, 'config_present': config_path.is_file()}


RUNTIME = configure()
