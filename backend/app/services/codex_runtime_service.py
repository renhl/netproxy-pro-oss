"""Local Codex discovery and read-only JSON-RPC catalog access. No inference here."""
import asyncio
import hashlib
import json
import os
import re
import shutil
import shlex
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

from app.config import _get_app_data_dir


class CodexRuntimeService:
    def __init__(self):
        self._probes = {}
        self._catalogs = {}
        self._catalog_lock = asyncio.Lock()

    def home(self):
        return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser()

    def tools_dir(self):
        return _get_app_data_dir() / 'tools' / 'codex'

    def candidates(self):
        paths = [
            (os.environ.get('NETPROXY_CODEX_BIN', ''), '环境指定'),
            ('/Applications/ChatGPT.app/Contents/Resources/codex', 'ChatGPT 应用'),
            ('/Applications/Codex.app/Contents/Resources/codex', 'Codex 应用'),
            (str(Path.home() / 'Applications/ChatGPT.app/Contents/Resources/codex'), '用户应用'),
            (str(Path.home() / 'Applications/Codex.app/Contents/Resources/codex'), '用户应用'),
            (str(Path.home() / '.local/bin/codex'), '用户安装'),
            ('/opt/homebrew/bin/codex', 'Homebrew'),
            ('/usr/local/bin/codex', '系统安装'),
            (shutil.which('codex') or '', 'PATH'),
        ]
        paths += [(str(p), 'NetProxy 专用') for p in self.tools_dir().glob('*/codex') if re.fullmatch(r'\d+\.\d+\.\d+', p.parent.name)]
        result, seen = [], set()
        for value, source in paths:
            path = Path(value).expanduser()
            if not value or not path.is_file() or not os.access(path, os.X_OK):
                continue
            resolved = str(path.resolve())
            if resolved in seen:
                continue
            seen.add(resolved)
            result.append({'id': hashlib.sha256(resolved.encode()).hexdigest()[:24], 'path': resolved, 'source': source})
        return result

    def environment(self, path):
        from app.services.ai_completion_client import ai_completion_client
        return ai_completion_client._codex_environment(path)

    def probe(self, path):
        try:
            stat = Path(path).stat()
            key = (path, stat.st_mtime_ns, stat.st_size)
        except OSError:
            return {'version': '未知', 'compatible': False, 'message': '可执行文件已失效'}
        cached = self._probes.get(key)
        if cached and cached[0] > time.monotonic():
            return dict(cached[1])
        from app.services.ai_completion_client import CODEX_DISABLED_FEATURES
        result = {'version': '未知', 'compatible': False, 'message': '版本不兼容或无法启动'}
        try:
            outputs = []
            for args in (['--version'], ['--help'], ['exec', '--help'], ['features', 'list'], ['login', '--help']):
                run = subprocess.run([path, *args], capture_output=True, text=True, env=self.environment(path), timeout=5, check=False)
                if run.returncode != 0:
                    break
                outputs.append(run.stdout + run.stderr)
            if outputs:
                match = re.search(r'codex-cli\s+(\d+\.\d+\.\d+)', outputs[0])
                if match:
                    result['version'] = match[1]
            if len(outputs) == 5:
                flags = ('--ask-for-approval', '--disable', '--ephemeral', '--ignore-user-config', '--ignore-rules', '--json', '--model', '--sandbox', '--skip-git-repo-check', '--color')
                available = {line.split()[0] for line in outputs[3].splitlines() if line.strip()}
                result['compatible'] = all(flag in outputs[1] + outputs[2] for flag in flags) and (set(CODEX_DISABLED_FEATURES) | {'skip_host_skill_discovery'}).issubset(available) and '--device-auth' in outputs[4] and 'app-server' in outputs[1]
                if result['compatible']:
                    result['message'] = '支持安全调用、模型目录和设备授权登录'
        except (OSError, subprocess.SubprocessError):
            pass
        self._probes = {k: v for k, v in self._probes.items() if v[0] > time.monotonic()}
        self._probes[key] = (time.monotonic() + 30, result)
        return dict(result)

    def runtimes(self):
        rows = [{**item, **self.probe(item['path'])} for item in self.candidates()]
        rows.sort(key=lambda row: (row['compatible'], tuple(int(n) for n in re.findall(r'\d+', row['version']))), reverse=True)
        return rows

    def resolve(self, runtime_id=None):
        rows = self.runtimes()
        if runtime_id:
            row = next((item for item in rows if item['id'] == runtime_id), None)
            if not row:
                raise ValueError('所选 Codex 已不存在，请重新选择；不会改用其他版本')
            return row
        override = os.environ.get('NETPROXY_CODEX_BIN')
        if override:
            row = next((item for item in rows if item['path'] == str(Path(override).expanduser().resolve())), None)
            if row:
                return row
            raise ValueError('NETPROXY_CODEX_BIN 指定的文件不存在')
        return rows[0] if rows else None

    def status(self, runtime_id=None):
        row = self.resolve(runtime_id)
        if not row:
            return {'installed': False, 'ready': False, 'logged_in': False, 'message': '未安装 Codex，可以为 NetProxy 单独安装'}
        result = {**row, 'installed': True, 'ready': False, 'logged_in': False, 'login_command': subprocess.list2cmdline([row['path'], 'login']) if os.name == 'nt' else shlex.quote(row['path']) + ' login'}
        if not row['compatible']:
            return result
        try:
            run = subprocess.run([row['path'], 'login', 'status'], capture_output=True, text=True, timeout=5, env=self.environment(row['path']), check=False)
            result['logged_in'] = run.returncode == 0
            result['ready'] = result['logged_in']
            result['message'] = '已登录 · 尚不代表模型调用已验证' if result['logged_in'] else '尚未登录，请通过官方设备授权登录'
        except (OSError, subprocess.SubprocessError):
            result['message'] = '读取登录状态失败，请重试'
        return result

    def config_identity(self):
        """No credential contents are read; refuse channel mismatch with safe exec mode."""
        path = self.home() / 'config.toml'
        raw = path.read_bytes() if path.is_file() else b''
        config = tomllib.loads(raw.decode()) if raw else {}
        if config.get('model_provider', 'openai') != 'openai' or config.get('model_providers', {}).get('openai') or config.get('openai_base_url') not in (None, 'https://api.openai.com/v1', 'https://api.openai.com/v1/') or config.get('chatgpt_base_url'):
            raise ValueError('当前 Codex 使用自定义服务通道，与安全调用模式不同。请在 API 接入中配置该通道，避免模型目录与实际调用不一致')
        auth = self.home() / 'auth.json'
        stamp = str(auth.stat().st_mtime_ns) if auth.is_file() else 'keychain'
        return hashlib.sha256(raw + str(self.home()).encode() + stamp.encode()).hexdigest()

    async def catalog(self, runtime_id=None, refresh=False):
        row = await asyncio.to_thread(self.resolve, runtime_id)
        if not row or not row['compatible']:
            raise ValueError('没有兼容的 Codex，请先安装或选择兼容版本')
        identity = await asyncio.to_thread(self.config_identity)
        key = (row['id'], row['version'], identity)
        cached = self._catalogs.get(key)
        if cached and not refresh:
            return {**cached, 'cached': True, 'stale': time.time() - cached['fetched_at'] > 300}
        async with self._catalog_lock:
            try:
                data = await self._read_catalog(row)
                result = {'models': data, 'runtime_id': row['id'], 'runtime_version': row['version'], 'fetched_at': time.time(), 'cached': False, 'stale': False, 'source': 'Codex model/list', 'warning': '目录不等于账号权限或可用额度；未执行模型调用测试'}
                self._catalogs = {key: result}
                return result
            except Exception:
                if cached:
                    return {**cached, 'cached': True, 'stale': True, 'warning': '刷新失败，当前为旧目录；请重新检查登录状态或网络'}
                raise ValueError('无法读取 Codex 模型目录，请检查登录、网络及版本；未调用模型') from None

    async def _read_catalog(self, row):
        from app.services.ai_completion_client import CODEX_DISABLED_FEATURES, ai_completion_client
        args = [row['path'], '--enable', 'skip_host_skill_discovery']
        for feature in CODEX_DISABLED_FEATURES:
            args += ['--disable', feature]
        args += ['-c', 'web_search="disabled"', 'app-server', '--stdio']
        process = None
        with tempfile.TemporaryDirectory(prefix='netproxy-codex-catalog-') as directory:
            try:
                process = await asyncio.create_subprocess_exec(*args, cwd=directory, env=self.environment(row['path']), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=4 * 1024 * 1024, start_new_session=os.name != 'nt')
                async def rpc(identifier, method, params):
                    process.stdin.write((json.dumps({'id': identifier, 'method': method, 'params': params}) + '\n').encode())
                    await process.stdin.drain()
                    while True:
                        line = await process.stdout.readline()
                        if not line:
                            raise ValueError('Codex 模型目录进程已退出')
                        message = json.loads(line)
                        if message.get('id') == identifier:
                            if 'error' in message:
                                raise ValueError('Codex 不支持当前模型目录协议')
                            return message['result']
                async def read():
                    await rpc(1, 'initialize', {'clientInfo': {'name': 'netproxy-pro', 'version': '1.3.1'}, 'capabilities': {}})
                    process.stdin.write(b'{"method":"initialized"}\n')
                    await process.stdin.drain()
                    models, seen, cursor = [], set(), None
                    for page in range(100):
                        result = await rpc(page + 2, 'model/list', {'limit': 100, 'includeHidden': True, 'cursor': cursor})
                        for item in result.get('data', []):
                            model = item.get('model') or item.get('id')
                            if not isinstance(model, str) or model in seen or len(model) > 160:
                                continue
                            seen.add(model)
                            models.append({'id': model, 'name': item.get('displayName') or model, 'description': str(item.get('description') or '')[:1200], 'hidden': bool(item.get('hidden')), 'is_default': bool(item.get('isDefault')), 'reasoning_efforts': [str(e['reasoningEffort']) for e in item.get('supportedReasoningEfforts', []) if isinstance(e, dict) and e.get('reasoningEffort')], 'default_reasoning_effort': item.get('defaultReasoningEffort')})
                        next_cursor = result.get('nextCursor')
                        if not next_cursor:
                            return models
                        if next_cursor == cursor:
                            raise ValueError('模型目录分页异常')
                        cursor = next_cursor
                    raise ValueError('模型目录过大，请升级客户端')
                return await asyncio.wait_for(read(), 25)
            finally:
                if process is not None:
                    await ai_completion_client._terminate_codex_process(process)

    def clear(self):
        self._probes.clear()
        self._catalogs.clear()


codex_runtime_service = CodexRuntimeService()
