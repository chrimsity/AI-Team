"""Build test projects without reading private input, run or configuration files."""
from contextlib import contextmanager
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    'board.py', 'dispatch.py', 'team.py', 'wecom_bridge.py',
    'README.md', 'AGENTS.md', '首页.md', '.board/template.html', '.board/live.js',
    'example/brief.md', 'example/check.py', 'example/sales.csv',
    'knowledge/证据核查.md', 'knowledge/任务验收.md',
    'templates/方法卡.md', 'templates/任务单.md', 'templates/status.json',
]
ROLES = ['researcher', 'executor', 'reviewer', 'librarian']


@contextmanager
def isolated_project():
    with TemporaryDirectory() as directory:
        project = Path(directory) / '临时 项目'
        for name in FILES + [f'.codex/agents/{role}.toml' for role in ROLES]:
            target = project / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        for folder in ['inbox', 'runs']:
            (project / folder).mkdir()
        yield project
