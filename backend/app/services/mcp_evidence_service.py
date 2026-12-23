"""MCP evidence broker: explicit calls only, bounded protocol, no model-controlled execution."""
import asyncio
from contextlib import asynccontextmanager
import json
from functools import wraps
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

import httpx

from app.services.ai_extension_store import digest


def redact(text):
    text = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+', r'\1{{REDACTED}}', text)
    text = re.sub(r'(?i)((?:[\"\']?)(?:api[_-]?key|password|access_token|refresh_token|secret|authorization|cookie)(?:[\"\']?)\s*[:=]\s*)([\"\']?)[^\n,;}]+', r'\1"{{REDACTED}}"', text)
    return text


class ExpiringVault:
    def __init__(self):
        self.items = {}

    def put(self, value):
        self.items = {key: item for key, item in self.items.items() if item[0] > time.monotonic()}
        if len(self.items) >= 40:
            self.items.pop(next(iter(self.items)))
        key = secrets.token_urlsafe(24)
        self.items[key] = (time.monotonic() + 1800, value)
        return key

    def get(self, key):
        item = self.items.get(key)
        if not item or item[0] <= time.monotonic():
            self.items.pop(key, None)
            raise ValueError('预览已过期，请重新取证或审核')
        return item[1]


catalogs = ExpiringVault()
evidence = ExpiringVault()
semaphore = asyncio.Semaphore(2)


class MCPClient:
    def __init__(self, resource):
        self.resource = resource
        self.sequence = 0
        self.session_id = None
        self.process = None
        self.http = None
        self.version = '2025-03-26'

    @asynccontextmanager
    async def connected(self):
        with tempfile.TemporaryDirectory(prefix='netproxy-mcp-') as directory:
            try:
                if self.resource['transport'] == 'http':
                    from app.services.ai_completion_client import ai_completion_client
                    self.http = httpx.AsyncClient(timeout=25, follow_redirects=False, trust_env=False, verify=ai_completion_client._ssl_verify(self.resource['url']))
                else:
                    if self.resource['transport'] == 'workspace':
                        args = [sys.executable, '-I', '-B', str(Path(__file__).with_name('workspace_mcp.py')), '--root', self.resource['root']]
                    else:
                        args = [self.resource['command'], *self.resource.get('args', [])]
                    env = {'HOME': directory, 'TMPDIR': directory, 'PATH': os.pathsep.join([str(Path(args[0]).parent), '/usr/bin', '/bin', '/opt/homebrew/bin']), 'LANG': 'en_US.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}
                    for name in self.resource.get('env_names', []):
                        if not os.environ.get(name):
                            raise ValueError(f'缺少凭据环境变量：{name}')
                        env[name] = os.environ[name]
                    self.process = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, cwd=directory, env=env, start_new_session=os.name != 'nt', limit=1024 * 1024)
                result = await self.rpc('initialize', {'protocolVersion': self.version, 'capabilities': {}, 'clientInfo': {'name': 'NetProxy Pro', 'version': '1.3.1'}})
                if result.get('protocolVersion') not in {'2024-11-05', '2025-03-26', '2025-06-18'}:
                    raise ValueError('MCP 协议版本尚未适配')
                self.version = result['protocolVersion']
                await self.rpc('notifications/initialized', {}, notification=True)
                yield self
            finally:
                if self.process:
                    from app.services.ai_completion_client import ai_completion_client
                    await asyncio.shield(ai_completion_client._terminate_codex_process(self.process))
                if self.http:
                    if self.session_id:
                        try:
                            await self.http.delete(self.resource['url'], headers=self.headers(), timeout=2)
                        except Exception:
                            pass
                    await self.http.aclose()

    def headers(self):
        result = {'Accept': 'application/json, text/event-stream', 'Accept-Encoding': 'identity', 'MCP-Protocol-Version': self.version}
        if self.session_id:
            result['Mcp-Session-Id'] = self.session_id
        name = self.resource.get('bearer_env')
        if name:
            if not os.environ.get(name):
                raise ValueError(f'缺少凭据环境变量：{name}')
            result['Authorization'] = 'Bearer ' + os.environ[name]
        return result

    async def rpc(self, method, params, notification=False):
        self.sequence += 1
        packet = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if not notification:
            packet['id'] = self.sequence
        if self.process:
            self.process.stdin.write((json.dumps(packet) + '\n').encode())
            await self.process.stdin.drain()
            if notification:
                return {}
            for _ in range(100):
                raw = await self.process.stdout.readline()
                if not raw:
                    raise ValueError('MCP 服务提前退出')
                reply = json.loads(raw)
                if not isinstance(reply, dict):
                    raise ValueError('MCP 消息必须是对象')
                if reply.get('method') and 'id' in reply:
                    self.process.stdin.write((json.dumps({'jsonrpc': '2.0', 'id': reply['id'], 'error': {'code': -32601, 'message': '客户端不提供 sampling、elicitation 或文件 roots'}}) + '\n').encode())
                    await self.process.stdin.drain()
                    continue
                if reply.get('id') == self.sequence:
                    break
            else:
                raise ValueError('MCP 消息数量超限')
        else:
            async with self.http.stream('POST', self.resource['url'], headers=self.headers(), json=packet) as response:
                response.raise_for_status()
                if response.headers.get('content-encoding', 'identity') not in {'identity', ''}:
                    raise ValueError('MCP 压缩响应暂不支持，请使用 identity 编码')
                self.session_id = response.headers.get('Mcp-Session-Id') or self.session_id
                if notification:
                    return {}
                raw = bytearray(); reply = None
                is_sse = 'text/event-stream' in response.headers.get('content-type', '')
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 1024 * 1024:
                        raise ValueError('MCP 响应超过 1 MB')
                    if is_sse:
                        normalized = bytes(raw).replace(b'\r\n', b'\n')
                        for event in normalized.split(b'\n\n')[:-1]:
                            data = b'\n'.join(line[5:].lstrip() for line in event.splitlines() if line.startswith(b'data:'))
                            if data:
                                candidate = json.loads(data)
                                if isinstance(candidate, dict) and candidate.get('id') == self.sequence:
                                    reply = candidate
                                    break
                        if reply is not None:
                            break
                if not is_sse:
                    reply = json.loads(raw)
        if not isinstance(reply, dict) or reply.get('id') != self.sequence or 'error' in reply or not isinstance(reply.get('result'), dict):
            raise ValueError('MCP 返回错误或不支持该请求；未执行自动重试')
        return reply['result']

    async def tools(self):
        rows, cursor, seen = [], None, set()
        for _ in range(16):
            response = await self.rpc('tools/list', {'cursor': cursor} if cursor else {})
            if not isinstance(response.get('tools'), list):
                raise ValueError('服务未提供 tools/list')
            rows.extend(response['tools'])
            if len(rows) > 200:
                raise ValueError('工具目录超过 200 项，请在服务端缩小范围')
            cursor = response.get('nextCursor')
            if not cursor:
                names = [t.get('name') for t in rows if isinstance(t, dict)]
                if len(names) != len(rows) or any(not isinstance(n, str) or not n or len(n) > 160 for n in names) or len(set(names)) != len(names):
                    raise ValueError('工具目录格式或名称不合法')
                for item in rows:
                    schema = item.get('inputSchema')
                    if not isinstance(schema, dict) or not isinstance(schema.get('properties', {}), dict) or not isinstance(schema.get('required', []), list):
                        raise ValueError('工具参数定义不合法')
                return rows
            if cursor in seen:
                raise ValueError('工具目录分页循环')
            seen.add(cursor)
        raise ValueError('工具目录分页超限')


def bounded(function):
    @wraps(function)
    async def wrapped(*args, **kwargs):
        return await asyncio.wait_for(function(*args, **kwargs), timeout=35)
    return wrapped


@bounded
async def discover(resource):
    async with semaphore:
        async with MCPClient(resource).connected() as client:
            tools = await client.tools()
    token = catalogs.put({'resource_id': resource['id'], 'revision': resource['revision'], 'tools': tools})
    return {'catalog_id': token, 'tools': tools, 'resource_revision': resource['revision'], 'message': '已发现工具，不代表工具只读或可信；每次调用仍需确认'}


@bounded
async def collect(resource, catalog_id, tool, arguments):
    catalog = catalogs.get(catalog_id)
    if catalog['resource_id'] != resource['id'] or catalog['revision'] != resource['revision']:
        raise ValueError('MCP 配置已变化，请重新连接和审核')
    old = next((item for item in catalog['tools'] if item['name'] == tool), None)
    if old is None or not isinstance(arguments, dict) or len(json.dumps(arguments).encode()) > 20000:
        raise ValueError('工具未授权或参数超过 20 KB')
    started = time.monotonic()
    async with semaphore:
        async with MCPClient(resource).connected() as client:
            current = next((item for item in await client.tools() if item['name'] == tool), None)
            if digest(current) != digest(old):
                raise ValueError('工具定义已变化，已阻止调用；请重新发现并审核')
            result = await client.rpc('tools/call', {'name': tool, 'arguments': arguments})
    if result.get('isError'):
        raise ValueError('工具报告执行失败；结果不确定时请核对外部服务，不自动重试')
    parts = [entry.get('text', '') for entry in result.get('content', []) if isinstance(entry, dict) and entry.get('type') == 'text']
    if result.get('structuredContent'):
        parts.append(json.dumps(result['structuredContent'], ensure_ascii=False))
    text = redact('\n'.join(parts))
    if not text or len(text.encode()) > 80000:
        raise ValueError('工具未返回文本，或返回超过 80 KB，请缩小查询范围')
    value = {'resource_id': resource['id'], 'resource_revision': resource['revision'], 'server': resource['name'], 'tool': tool, 'text': text, 'hash': digest(text), 'duration_ms': round((time.monotonic() - started) * 1000), 'created_at': time.time(), 'source': 'workspace_code' if resource['transport'] == 'workspace' and tool == 'read_file' else 'mcp', 'arguments': redact(json.dumps(arguments, ensure_ascii=False))}
    identifier = evidence.put(value)
    return {**value, 'evidence_id': identifier, 'warning': '常见凭据已隐藏，但不能保证完整脱敏。请审核后再发送模型；取消不能撤回已经完成的外部操作'}
