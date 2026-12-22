"""Regenerate the local project snapshot and Obsidian index using Python 3.8+."""
import datetime as dt
import html
import json
import os
from pathlib import Path
import re
import tempfile
import posixpath

ROOT = Path(__file__).resolve().parent
DOCS = {'report': '成果简报', 'task': '任务单', 'review': '审核记录', 'notes': '方法建议'}
ROLES = ['主管', '研究员', '执行员', '审核员', '知识管理员']
LIMIT = 512 * 1024


def read(path):
    if path.is_symlink() or not path.is_file():
        return ''
    if path.stat().st_size > LIMIT:
        return '文档过大，预览已省略。请在项目中查看原件。'
    return path.read_text(encoding='utf-8-sig', errors='replace').strip()


def inline(line, path):
    def link(m):
        if m[1]:
            dest = m[1].split('#')[0].strip()
            if not dest.endswith('.md'):
                dest += '.md'
            label = m[2] or m[1]
        else:
            label = m[3]
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), m[4].split('#')[0]))
        return '<button class="ref" data-ref="' + html.escape(dest) + '">' + html.escape(label) + '</button>'
    out = []
    pos = 0
    for match in re.finditer(r'\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|\[([^\]]+)\]\(([^)]+)\)', line):
        out.append(html.escape(line[pos:match.start()]))
        out.append(link(match))
        pos = match.end()
    out.append(html.escape(line[pos:]))
    return ''.join(re.sub(r'`([^`]+)`',r'<code>\1</code>',re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',x))
                   if not x.startswith('<button') else x for x in out)


def render(text, path):
    lines = re.sub(r'\A---\n.*?\n---\n', '', text, flags=re.S).splitlines()
    out, table = [], False
    for line in lines + ['']:
        s = line.strip()
        if s.startswith('|') and s.endswith('|'):
            if re.fullmatch(r'[|: -]+',s):
                continue
            tag = 'td' if table else 'th'
            if not table:
                out.append('<div class="scroll"><table>')
            table = True
            out.append('<tr>' + ''.join(f'<{tag}>{inline(c.strip(), path)}</{tag}>' for c in s[1:-1].split('|')) + '</tr>')
            continue
        if table:
            out.append('</table></div>')
            table = False
        if not s:
            continue
        heading = re.match(r'^(#+)\s+(.*)',s)
        tag = ('h3' if len(heading[1]) == 1 else 'h4') if heading else 'p'
        body = heading[2] if heading else re.sub(r'^- \[ \] ', '□ ', re.sub(r'^- (?!\[ \])', '• ', s))
        out.append(f'<{tag}>{inline(body, path)}</{tag}>')
    return ''.join(out)


def store(path, text):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent,delete=False) as f:
        f.write(text)
    os.replace(f.name, path)


def write_board(snapshot=None):
    stamp = dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M')
    tasks, notes, pages = [], [], {}
    def add(p):
        text = read(p)
        name = p.relative_to(ROOT).as_posix()
        if text:
            pages[name] = render(text, name)
            return name
    for folder in ('runs','knowledge'):
        if (ROOT / folder).is_symlink() or not (ROOT / folder).is_dir():
            raise ValueError('请检查目录 ' + folder)
    for p in sorted((ROOT/'runs').iterdir(), reverse=True):
        if p.is_symlink() or not p.is_dir() or p.name.startswith('.'):
            continue
        docs = {k: add(p/(k+'.md')) for k in DOCS}
        raw = read(p / 'status.json')
        if not any(docs.values()) and not raw:
            continue
        try:
            meta = json.loads(raw or '{}')
            if not isinstance(meta, dict):
                raise ValueError
        except ValueError:
            print('进度文件格式不正确，按未标注处理', p.name)
            meta = {}
        def choose(key, choices, default):
            return meta[key] if meta.get(key) in choices else default
        state = choose('state',['待开始','进行中','待核实','已完成','暂停','已取消','已中断','失败','排队中'],'未标注')
        if state == '已完成' and not docs['report']:
            state = '待核实'
        kind = choose('type',['演练','业务'],'未分类')
        review = choose('review',['通过','自检','需修正','证据不足','待审'],'待审') if docs['review'] else '待审'
        if review == '通过' and not docs['report']:
            review = '待审'
        if state == '已完成' and review in ('需修正','待审'):
            state = '待核实'
        title = str(meta.get('title') or p.name).replace('\n',' ')[:130]
        date = str(meta.get('date') or p.name[:10])
        try:
            date = dt.date.fromisoformat(date).isoformat()
        except ValueError:
            date = '日期未填'
        roles = meta.get('roles', {})
        roles = {k:v for k,v in roles.items() if k in ROLES and isinstance(v,str) and v.strip()} if isinstance(roles,dict) else {}
        tasks.append(dict(title=title, date=date, state=state, kind=kind, review=review, roles=roles, docs=docs, id=p.name,stage=str(meta.get('stage') or '')[:160]))
    tasks.sort(key=lambda t:t['date'] if t['date']!='日期未填' else '', reverse=True)
    for p in sorted((ROOT/'knowledge').glob('*.md')):
        if not p.name.startswith('.') and add(p):
            notes.append(dict(title=p.stem, page='knowledge/'+p.name))
    for f in ['首页.md','templates/任务单.md','templates/方法卡.md','AGENTS.md','example/brief.md','example/sales.csv']:
        add(ROOT/f)
    idx = ['---','tags:','  - 团队/索引','---','# 任务与知识索引','',f'[[首页]] · 更新于 {stamp} · 本页自动生成，请在源笔记中编辑。','']
    def wiki(path, label):
        if re.search(r'[\[\]|#^\n]', path):
            return '文件名含特殊符号，请在目录查找'
        return '[['+path[:-3]+'|'+label.replace('|',' ').replace(']','').replace('[','')+']]'
    for section in ['业务','演练','未分类']:
        idx += ['## '+section,'']
        match = [t for t in tasks if t['kind']==section]
        if not match:
            idx += ['暂无任务。','']
        for t in match:
            links = [wiki(v,DOCS[k]) for k,v in t['docs'].items() if v]
            idx += ['### '+t['title'], '', ' · '.join([t['date'], t['state'], '审核'+t['review']]), '', ' · '.join(links) or '暂无文档。','']
    idx += ['## 共享知识','']+['- '+wiki(n['page'],n['title']) for n in notes]
    store(ROOT/'任务索引.md','\n'.join(idx)+'\n')
    add(ROOT/'任务索引.md')
    data = dict(tasks=tasks,notes=notes,pages=pages,stamp=stamp,labels=DOCS,roles=ROLES)
    if snapshot is not None:
        snapshot.update(data)
    blob = json.dumps(data, ensure_ascii=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    template = (ROOT/'.board/template.html').read_text(encoding='utf8')
    if template.count('@@DATA@@') != 1:
        raise ValueError('工作台模板不完整')
    out = ROOT/'工作台.html'
    store(out,template.replace('@@DATA@@',blob))
    if snapshot is None:
        print(f'已更新 {len(tasks)} 个任务和 {len(notes)} 条共享知识。',out.as_uri())
    return out


if __name__ == '__main__':
    write_board()
