"""Versioned, local extension registry. Import is data ingestion, never execution."""
from contextlib import contextmanager
import hashlib
import json
import os
import re
import sqlite3
import stat
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

from app.config import _get_app_data_dir

MAX_DOCUMENT = 180000
MAX_BUNDLE = 400000


def digest(value):
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def check_text(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > MAX_DOCUMENT or '\x00' in text:
        raise ValueError('文档必须为非空 UTF-8 文本，大小不超过 180 KB')
    if re.search(r'-----BEGIN .*PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{24,}', text):
        raise ValueError('发现疑似凭据，请移除后重新导入')
    return text


def skill_payload(document, references=None, name=None):
    check_text(document)
    match = re.search(r'^name:\s*[\"\']?([^\n\"\']+)', document, re.M)
    references = references or []
    if len(references) > 12:
        raise ValueError('最多附带 12 份参考文档')
    for item in references:
        check_text(item['content'])
        if '\\' in item['name'] or not item['name'].startswith('references/') or not item['name'].endswith('.md') or PurePosixPath(item['name']).is_absolute() or '..' in PurePosixPath(item['name']).parts:
            raise ValueError('参考文档路径越界')
    if len(json.dumps(references, ensure_ascii=False).encode()) + len(document.encode()) > MAX_BUNDLE:
        raise ValueError('技能与参考资料合计不能超过 400 KB')
    warnings = ['仅执行分析说明；不会自动运行脚本、读取任意目录、安装依赖或执行后置动作']
    for pattern, label in [(r'(?i)\b(bash|python3?|scripts/|npx|uvx)\b', '包含程序或脚本说明：不会执行'), (r'(?i)jira|weknora|sls|mysql', '依赖外部系统：未授权的取证与写入步骤跳过并报告缺失'), (r'(?i)repo_path|Read tool|rg -n', '代码分析需要用户提供或通过已授权工具读取代码证据')]:
        if re.search(pattern, document):
            warnings.append(label)
    return {'name': (name or (match.group(1).strip() if match else '导入的分析技能'))[:100], 'document': document, 'references': references, 'warnings': warnings, 'enabled': False}


def read_skill(path):
    source = Path(path).expanduser().resolve(strict=True)
    refs, ignored = [], []
    if source.is_file() and source.suffix.lower() == '.zip':
        if source.stat().st_size > 4 * 1024 * 1024:
            raise ValueError('ZIP 压缩包不能超过 4 MB')
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > 200 or sum(i.file_size for i in entries) > 4 * 1024 * 1024:
                raise ValueError('压缩包文件数或解压大小超限')
            for entry in entries:
                name = PurePosixPath(entry.filename)
                if name.is_absolute() or '..' in name.parts or '\\' in entry.filename or stat.S_ISLNK(entry.external_attr >> 16):
                    raise ValueError('压缩包包含不安全路径或链接')
            mains = [e for e in entries if PurePosixPath(e.filename).name.lower() in {'skill.md', 'bug_analyzer.md'}]
            if len(mains) != 1:
                raise ValueError('ZIP 中必须有且只有一个 SKILL.md 或 BUG_ANALYZER.md')
            main = mains[0]
            document = archive.read(main).decode('utf-8-sig')
            prefix = str(PurePosixPath(main.filename).parent)
            prefix = '' if prefix == '.' else prefix + '/'
            for entry in entries:
                if entry.filename.startswith(prefix + 'references/') and entry.filename.endswith('.md'):
                    refs.append({'name': entry.filename[len(prefix):], 'content': archive.read(entry).decode('utf-8-sig')})
                elif not entry.is_dir() and entry != main:
                    ignored.append(entry.filename)
    else:
        if source.is_dir():
            mains = [p for p in source.iterdir() if p.name.lower() in {'skill.md', 'bug_analyzer.md'}]
            if len(mains) != 1:
                raise ValueError('请选择包含唯一 SKILL.md 的目录，或直接选择 Markdown 文件')
            main = mains[0]
        else:
            main = source
        if main.is_symlink() or main.suffix.lower() != '.md' or main.stat().st_size > MAX_DOCUMENT:
            raise ValueError('只读取普通 Markdown 文件，不接受链接或超大文件')
        document = main.read_text(encoding='utf-8-sig')
        reference_dir = main.parent / 'references'
        if reference_dir.is_dir() and not reference_dir.is_symlink():
            for item in sorted(reference_dir.iterdir()):
                if item.is_file() and not item.is_symlink() and item.suffix.lower() == '.md':
                    if item.stat().st_size > MAX_DOCUMENT:
                        raise ValueError('参考文档过大')
                    refs.append({'name': 'references/' + item.name, 'content': item.read_text(encoding='utf-8-sig')})
                    if len(refs) > 12:
                        raise ValueError('参考文档超过 12 份，请分拆技能')
        ignored = [p.name for p in main.parent.iterdir() if p.name in {'scripts', '.env', 'config', 'node_modules'}]
    payload = skill_payload(document, refs)
    payload['ignored'] = ignored[:50]
    return payload


def validate_mcp(value):
    name = str(value.get('name', '')).strip()[:100]
    transport = value.get('transport', 'stdio')
    if not name or transport not in {'stdio', 'http', 'workspace'}:
        raise ValueError('请填写名称，并选择 stdio、http 或 workspace')
    result = {'name': name, 'transport': transport, 'enabled': bool(value.get('enabled', False))}
    if value.get('env') or value.get('headers'):
        raise ValueError('不导入明文环境变量或鉴权头；请使用 env_names / bearer_env 引用')
    if transport == 'stdio':
        command = str(value.get('command', ''))
        args = value.get('args', [])
        if not Path(command).is_absolute() or Path(command).name in {'sh', 'bash', 'zsh', 'npx', 'uvx', 'curl', 'wget', 'sudo'}:
            raise ValueError('使用已安装程序的绝对路径；不允许 shell、提权或自动下载安装包装器')
        if not isinstance(args, list) or len(args) > 30 or any(not isinstance(a, str) or len(a) > 2000 or a in {'-c', '--eval', '-e'} for a in args):
            raise ValueError('参数必须是有限的字符串数组，禁止内联执行代码')
        if any(re.search(r'(?i)^--?(?:api[-_]?key|token|password|secret|authorization|cookie)(?:=|$)|\bbearer\s|\bsk-[A-Za-z0-9_-]{20,}', arg) for arg in args):
            raise ValueError('不要将凭据放在命令参数中，请使用环境变量引用')
        env_names = value.get('env_names', [])
        if not isinstance(env_names, list) or len(env_names) > 20 or any(not re.fullmatch(r'NETPROXY_MCP_[A-Z0-9_]{1,80}', n) for n in env_names):
            raise ValueError('凭据变量只接受 NETPROXY_MCP_ 前缀的名称，不接受值')
        result.update(command=command, args=args, env_names=env_names)
    elif transport == 'http':
        url = str(value.get('url', ''))
        parsed = urlparse(url)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname or (parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in {'localhost', '127.0.0.1', '::1'})):
            raise ValueError('使用不含凭据或查询参数的 HTTPS 地址；仅本机允许 HTTP')
        bearer = value.get('bearer_env', '')
        if bearer and not re.fullmatch(r'NETPROXY_MCP_[A-Z0-9_]{1,80}', bearer):
            raise ValueError('Bearer 凭据仅引用 NETPROXY_MCP_ 环境变量')
        result.update(url=url, bearer_env=bearer)
    else:
        root = Path(str(value.get('root', ''))).expanduser()
        if not root.is_absolute() or not root.is_dir() or root.resolve() in {Path('/'), Path.home(), _get_app_data_dir().resolve()}:
            raise ValueError('请选择具体项目目录，不能授权根目录、用户主目录或应用数据目录')
        resolved = root.resolve()
        protected = _get_app_data_dir().resolve()
        if resolved in protected.parents or any(part in {'.ssh', '.aws', '.codex', '.claude', '.agents', '.config'} for part in resolved.parts) or str(resolved) in {'/Applications', '/Library', '/System', '/private', '/private/tmp', '/private/var', '/Volumes'}:
            raise ValueError('不能授权系统、凭据目录或应用数据的上级目录')
        result['root'] = str(resolved)
    return result


class ExtensionStore:
    @contextmanager
    def connect(self):
        folder = _get_app_data_dir() / 'ai-extensions'
        folder.mkdir(mode=0o700, exist_ok=True)
        db = sqlite3.connect(folder / 'registry.sqlite', timeout=5)
        os.chmod(folder / 'registry.sqlite', 0o600)
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE IF NOT EXISTS resources (id TEXT PRIMARY KEY, kind TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL, hash TEXT NOT NULL, updated REAL NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS versions (id TEXT, revision INTEGER, payload TEXT, hash TEXT, updated REAL, PRIMARY KEY(id,revision))')
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def decode(row):
        return {**json.loads(row['payload']), 'id': row['id'], 'kind': row['kind'], 'revision': row['revision'], 'hash': row['hash'], 'updated_at': row['updated']}

    def list(self, kind=None):
        with self.connect() as db:
            return [self.decode(r) for r in db.execute('SELECT * FROM resources ORDER BY updated DESC') if kind is None or r['kind'] == kind]

    def get(self, identifier):
        with self.connect() as db:
            row = db.execute('SELECT * FROM resources WHERE id=?', (identifier,)).fetchone()
        if not row:
            raise ValueError('资源不存在或已删除')
        return self.decode(row)

    def save(self, kind, value, identifier=None, revision=None):
        if not isinstance(value.get('enabled', False), bool):
            raise ValueError('启用状态必须为布尔值')
        if kind == 'skill':
            payload = skill_payload(value['document'], value.get('references'), value.get('name'))
            payload['enabled'] = bool(value.get('enabled', False))
            payload['ignored'] = value.get('ignored', [])[:50]
        elif kind == 'mcp':
            payload = validate_mcp(value)
        elif kind == 'plan':
            from app.services.ai_analysis_plans import plan_payload
            payload = plan_payload(value)
        else:
            raise ValueError('不支持的资源类型')
        fingerprint = digest(payload)
        encoded = json.dumps(payload, ensure_ascii=False)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if kind == 'plan' and payload['enabled']:
                from app.services.ai_analysis_plans import check_plan_dependencies
                def lookup(resource_id):
                    row = db.execute('SELECT * FROM resources WHERE id=?', (resource_id,)).fetchone()
                    if not row:
                        raise ValueError('方案依赖不存在，请重新绑定')
                    return self.decode(row)
                check_plan_dependencies(payload, lookup)
            if identifier:
                old = db.execute('SELECT * FROM resources WHERE id=?', (identifier,)).fetchone()
                if not old or old['revision'] != revision or old['kind'] != kind:
                    raise ValueError('配置已变化，请刷新后核对；未覆盖现有修改')
                if old['hash'] == fingerprint:
                    return self.decode(old)
                next_revision = old['revision'] + 1
            else:
                if kind == 'skill':
                    for existing in db.execute('SELECT * FROM resources WHERE kind=?', (kind,)):
                        prior = json.loads(existing['payload'])
                        if all(prior.get(key) == payload.get(key) for key in ('name', 'document', 'references')):
                            return self.decode(existing)
                old = db.execute('SELECT * FROM resources WHERE kind=? AND hash=?', (kind, fingerprint)).fetchone()
                if old:
                    return self.decode(old)
                identifier, next_revision = uuid.uuid4().hex, 1
            now = time.time()
            db.execute('INSERT OR REPLACE INTO resources VALUES (?,?,?,?,?,?)', (identifier, kind, next_revision, encoded, fingerprint, now))
            db.execute('INSERT INTO versions VALUES (?,?,?,?,?)', (identifier, next_revision, encoded, fingerprint, now))
        return self.get(identifier)

    def resolve_plan(self, identifier, revision):
        from app.services.ai_analysis_plans import check_plan_dependencies
        with self.connect() as db:
            db.execute('BEGIN')
            def lookup(resource_id):
                row = db.execute('SELECT * FROM resources WHERE id=?', (resource_id,)).fetchone()
                if not row:
                    raise ValueError('方案或依赖不存在，请刷新后重新绑定')
                return self.decode(row)
            plan = lookup(identifier)
            if plan['kind'] != 'plan' or not plan['enabled'] or plan['revision'] != revision:
                raise ValueError('方案未启用或版本已变化，请刷新后重新审核')
            return plan, check_plan_dependencies(plan, lookup)

    def delete(self, identifier, revision):
        with self.connect() as db:
            deleted = db.execute('DELETE FROM resources WHERE id=? AND revision=?', (identifier, revision)).rowcount
            if not deleted:
                raise ValueError('资源已变化，请刷新后再删除')
            db.execute('DELETE FROM versions WHERE id=?', (identifier,))

    def versions(self, identifier):
        with self.connect() as db:
            rows = db.execute('SELECT revision,hash,updated FROM versions WHERE id=? ORDER BY revision DESC LIMIT 20', (identifier,))
            return [dict(r) for r in rows]

    def restore(self, identifier, current_revision, target_revision):
        current = self.get(identifier)
        with self.connect() as db:
            row = db.execute('SELECT payload FROM versions WHERE id=? AND revision=?', (identifier, target_revision)).fetchone()
        if not row:
            raise ValueError('历史版本不存在')
        payload = json.loads(row['payload']); payload['enabled'] = False
        return self.save(current['kind'], payload, identifier, current_revision)


extension_store = ExtensionStore()
