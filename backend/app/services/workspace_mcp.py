"""Dependency-free MCP stdio server for bounded, read-only project evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

DENIED = {'.git', '.env', '.ssh', '.aws', '.codex', '.claude', '.agents', 'node_modules', 'venv', '.venv', 'ai-extensions', 'certificates'}
EXTENSIONS = {'.py', '.go', '.js', '.ts', '.tsx', '.vue', '.java', '.rs', '.c', '.h', '.cpp', '.md', '.txt', '.sql'}
TOOLS = [
    {'name': 'read_file', 'description': '读取授权项目内文本代码，最多 300 行；拒绝敏感文件与链接。', 'inputSchema': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'start': {'type': 'integer'}, 'limit': {'type': 'integer'}}, 'required': ['path']}, 'annotations': {'readOnlyHint': True}},
    {'name': 'search', 'description': '在授权项目内按字面文本搜索，最多检查 300 文件、返回 30 个命中。', 'inputSchema': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']}, 'annotations': {'readOnlyHint': True}},
]


def allowed(root, relative):
    candidate = Path(relative)
    if candidate.is_absolute() or '..' in candidate.parts or any(part.startswith('.') or part in DENIED for part in candidate.parts):
        raise ValueError('文件超出授权范围')
    path = root / candidate
    for ancestor in [path, *path.parents]:
        if ancestor == root:
            break
        if ancestor.is_symlink():
            raise ValueError('不读取符号链接')
    if path.suffix.lower() not in EXTENSIONS or any(word in path.name.lower() for word in ('credential', 'secret', 'auth.json', 'password')):
        raise ValueError('不读取敏感或非代码文件')
    if not path.resolve().is_relative_to(root):
        raise ValueError('路径越界')
    return path


def read_code(root, relative):
    path = allowed(root, relative)
    nofollow = getattr(os, 'O_NOFOLLOW', 0)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | nofollow)
    try:
        parts = Path(relative).parts
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=directory)
            os.close(directory); directory = child
        descriptor = os.open(parts[-1], os.O_RDONLY | nofollow, dir_fd=directory)
        with os.fdopen(descriptor, 'rb') as file:
            raw = file.read(128001)
    finally:
        os.close(directory)
    if len(raw) > 128000 or b'\0' in raw:
        raise ValueError('文件过大或为二进制')
    return raw.decode('utf-8'), hashlib.sha256(raw).hexdigest()


def call(root, name, args):
    if name == 'read_file':
        text, fingerprint = read_code(root, str(args.get('path', '')))
        start = max(1, int(args.get('start', 1))); limit = max(1, min(300, int(args.get('limit', 120))))
        lines = text.splitlines()
        return {'file': args['path'], 'sha256': fingerprint, 'start': start, 'total_lines': len(lines), 'content': '\n'.join(f'{i + 1}: {line}' for i, line in enumerate(lines) if start - 1 <= i < start - 1 + limit)}
    if name == 'search':
        query = str(args.get('query', ''))
        if not query or len(query) > 200:
            raise ValueError('搜索词须为 1–200 字符')
        hits, checked, visited = [], 0, 0
        for directory, dirs, files in os.walk(root, followlinks=False):
            visited += 1
            if visited > 200:
                break
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in DENIED and not (Path(directory) / d).is_symlink()]
            for filename in files:
                if checked >= 300 or len(hits) >= 30:
                    return {'hits': hits, 'bounded': True}
                relative = str((Path(directory) / filename).relative_to(root))
                checked += 1
                try:
                    text, _ = read_code(root, relative)
                    for line, value in enumerate(text.splitlines(), 1):
                        if query in value:
                            hits.append({'file': relative, 'line': line, 'text': value[:400]})
                            if len(hits) >= 30:
                                break
                except (OSError, ValueError, UnicodeError):
                    continue
        return {'hits': hits, 'bounded': visited > 200}
    raise ValueError('未知或未授权工具')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--root', required=True)
    root = Path(parser.parse_args().root).resolve(strict=True)
    for line in sys.stdin:
        if len(line) > 100000:
            break
        message = json.loads(line); identifier = message.get('id')
        if identifier is None:
            continue
        try:
            method = message.get('method')
            if method == 'initialize':
                result = {'protocolVersion': '2025-03-26', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'netproxy-workspace', 'version': '1.0'}}
            elif method == 'tools/list':
                result = {'tools': TOOLS}
            elif method == 'tools/call':
                params = message.get('params', {})
                value = call(root, params.get('name'), params.get('arguments') or {})
                result = {'content': [{'type': 'text', 'text': json.dumps(value, ensure_ascii=False)}], 'isError': False}
            else:
                raise ValueError('不支持的方法')
            output = {'jsonrpc': '2.0', 'id': identifier, 'result': result}
        except Exception:
            output = {'jsonrpc': '2.0', 'id': identifier, 'error': {'code': -32602, 'message': '参数无效、读取失败或超出授权范围'}}
        print(json.dumps(output, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
