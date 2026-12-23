"""User-initiated, application-private Codex setup. No arbitrary URLs or shell commands."""
import asyncio
import hashlib
import json
import os
import platform
import re
import shutil
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from app.services.codex_runtime_service import codex_runtime_service as runtime

# Official release digests, pinned and reviewed with this NetProxy release.
CODEX_RELEASE = '0.154.0'
CODEX_ASSETS = {
    'arm64': ('aarch64', 88080735, '344310a0a591c1b192e04feff304321a69907c9498baaac331ca7e16ebcef9d7'),
    'x86_64': ('x86_64', 95929450, '1219c837d8f813b493a424c125c0038b5d9ca16279bc6d3fe6ce037a3e18a6e7'),
}


class OfficialRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, url):
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname not in {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'} or parsed.username or parsed.password:
            raise ValueError('官方下载重定向到非信任来源，已停止')
        return super().redirect_request(request, fp, code, msg, headers, url)


class CodexSetupService:
    def __init__(self):
        self.job = None
        self.task = None
        self.cancelled = threading.Event()
        self.process = None

    def plan(self):
        machine = platform.machine().lower()
        supported = platform.system() == 'Darwin' and machine in CODEX_ASSETS
        if not supported:
            return {'supported': False, 'message': '应用内安装暂支持 Apple Silicon / Intel macOS；其他平台请按官方说明安装', 'official_url': 'https://github.com/openai/codex#quickstart'}
        arch, size, digest = CODEX_ASSETS[machine]
        asset = f'codex-{arch}-apple-darwin.tar.gz'
        return {'supported': True, 'version': CODEX_RELEASE, 'size_bytes': size, 'sha256': digest, 'url': f'https://github.com/openai/codex/releases/download/rust-v{CODEX_RELEASE}/{asset}', 'binary_name': f'codex-{arch}-apple-darwin', 'directory': str(runtime.tools_dir() / CODEX_RELEASE), 'message': '只安装官方 CLI 到 NetProxy 用户目录，不修改系统 PATH、不覆盖其他 Codex；安装后校验兼容性，不自动登录或调用模型'}

    def public_job(self):
        snapshot = (self.job or {}).copy()  # Download progress is updated by the owned worker thread.
        return {k: v for k, v in snapshot.items() if not k.startswith('_')} or None

    def start(self, kind, runtime_id=None):
        if self.job and self.job['status'] == 'running':
            raise ValueError('已有安装或登录任务，请先完成或取消')
        if kind == 'install' and not self.plan()['supported']:
            raise ValueError(self.plan()['message'])
        self.cancelled = threading.Event()
        self.job = {'id': uuid4().hex, 'kind': kind, 'status': 'running', 'phase': 'starting', 'message': '正在准备', 'cancellable': True, 'bytes_downloaded': 0, 'started_at': time.time()}
        self.task = asyncio.create_task(self._run(kind, runtime_id))
        return self.public_job()

    async def _run(self, kind, runtime_id):
        try:
            if kind == 'install':
                await asyncio.to_thread(self._install, self.plan())
            elif kind == 'login':
                await self._login(runtime_id)
            else:
                raise ValueError('不支持此安装操作')
            if self.cancelled.is_set():
                self.job.update(status='cancelled', message='已停止等待；已经完成的安装或授权不会被自动撤销')
            else:
                self.job.update(status='done', message='已安装并通过兼容性校验，请选择该版本并登录' if kind == 'install' else '官方登录流程已完成，请刷新状态与模型目录')
        except Exception as exc:
            if self.cancelled.is_set():
                self.job.update(status='cancelled', message='已取消；保留原有版本和登录状态')
            else:
                self.job.update(status='error', message=str(exc) if isinstance(exc, ValueError) else '操作失败，请检查网络、磁盘空间、系统权限和官方服务；未自动重试')
        finally:
            self.job['cancellable'] = False
            self.job.pop('user_code', None)
            self.job.pop('verification_url', None)
            runtime.clear()

    def _check_cancelled(self):
        if self.cancelled.is_set():
            raise ValueError('任务已取消')

    def _install(self, plan):
        self._check_cancelled()
        root = runtime.tools_dir()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = root / CODEX_RELEASE
        with tempfile.TemporaryDirectory(prefix='.install-', dir=root) as directory:
            stage = Path(directory)
            archive = stage / 'codex.tar.gz'
            self.job.update(phase='downloading', message='正在下载官方发布包', size_bytes=plan['size_bytes'])
            import ssl
            import certifi
            try:
                import truststore
                context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            except ImportError:
                context = ssl.create_default_context(cafile=certifi.where())
            opener = urllib.request.build_opener(OfficialRedirects(), urllib.request.HTTPSHandler(context=context))
            digest = hashlib.sha256()
            deadline = time.monotonic() + 10 * 60
            request = urllib.request.Request(plan['url'], headers={'User-Agent': 'NetProxy-Pro-Codex-Setup'})
            with opener.open(request, timeout=20) as response, archive.open('wb') as output:
                if urlparse(response.url).scheme != 'https':
                    raise ValueError('下载来源不安全')
                while True:
                    self._check_cancelled()
                    if time.monotonic() > deadline:
                        raise ValueError('下载超过 10 分钟，已停止；原有版本保持不变')
                    chunk = response.read1(128 * 1024)
                    if not chunk:
                        break
                    self.job['bytes_downloaded'] += len(chunk)
                    if self.job['bytes_downloaded'] > plan['size_bytes']:
                        raise ValueError('发布包大小不符，已停止安装')
                    digest.update(chunk)
                    output.write(chunk)
            if self.job['bytes_downloaded'] != plan['size_bytes'] or digest.hexdigest() != plan['sha256']:
                raise ValueError('官方发布包 SHA-256 或大小不符，已停止安装')
            self.job.update(phase='verifying', message='校验通过，正在检查兼容性')
            binary = stage / 'codex'
            with tarfile.open(archive, 'r:gz') as source:
                members = source.getmembers()
                matches = [m for m in members if m.name == plan['binary_name']]
                if len(members) > 32 or len(matches) != 1 or not matches[0].isfile() or matches[0].size > 512 * 1024 * 1024:
                    raise ValueError('发布包结构异常，已拒绝解压')
                with source.extractfile(matches[0]) as incoming, binary.open('wb') as output:
                    while True:
                        self._check_cancelled()
                        chunk = incoming.read(128 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
            binary.chmod(0o700)
            probe = runtime.probe(str(binary))
            if not probe['compatible'] or probe['version'] != CODEX_RELEASE:
                raise ValueError('下载的版本未通过安全调用兼容性校验，未替换任何现有版本')
            self._check_cancelled()
            self.job.update(phase='installing', cancellable=False, message='正在完成安装')
            if target.exists():
                existing = target / 'codex'
                def file_hash(path):
                    with path.open('rb') as stream:
                        return hashlib.file_digest(stream, 'sha256').digest()
                if not existing.is_file() or file_hash(existing) != file_hash(binary):
                    raise ValueError('同版本目录已有不同文件，为保护原安装已停止；请检查高级设置')
            else:
                ready = stage / 'ready'
                ready.mkdir(mode=0o700)
                shutil.move(str(binary), ready / 'codex')
                (ready / 'release.json').write_text(json.dumps({'version': CODEX_RELEASE, 'archive_sha256': plan['sha256']}))
                os.replace(ready, target)
            self.job['installed_directory'] = str(target)

    async def _login(self, runtime_id):
        from app.services.ai_completion_client import ai_completion_client
        row = await asyncio.to_thread(runtime.resolve, runtime_id)
        if not row or not row['compatible']:
            raise ValueError('请先选择兼容的 Codex 版本')
        self.job.update(phase='authorizing', message='正在申请官方设备授权码；完成登录前不会调用模型')
        try:
            with tempfile.TemporaryDirectory(prefix='netproxy-codex-login-') as directory:
                self.process = await asyncio.create_subprocess_exec(row['path'], 'login', '--device-auth', cwd=directory, env=runtime.environment(row['path']), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=os.name != 'nt')
                async def read():
                    buffer = ''
                    while True:
                        chunk = await self.process.stdout.read(1024)
                        if not chunk:
                            break
                        self._check_cancelled()
                        buffer = (buffer + chunk.decode('utf-8', errors='replace'))[-16000:]
                        clean = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', buffer)
                        for candidate in re.findall(r'https://[^\s<>"\x1b]+', clean):
                            url = urlparse(candidate)
                            if url.hostname == 'auth.openai.com' and url.path == '/codex/device' and not url.query and not url.fragment:
                                self.job['verification_url'] = 'https://auth.openai.com/codex/device'
                        code = re.search(r'\b[A-Z0-9]{4,6}-[A-Z0-9]{4,6}\b', clean)
                        if code and self.job.get('verification_url'):
                            self.job.update(user_code=code[0], message='请打开官方授权页并输入设备码。不要将设备码发给其他人')
                    if await self.process.wait() != 0:
                        raise ValueError('官方设备授权未完成或已过期。可重试，或在终端运行 codex login 后刷新状态')
                try:
                    await asyncio.wait_for(read(), 10 * 60)
                except asyncio.TimeoutError:
                    raise ValueError('官方设备授权已超时，请重新获取授权码') from None
        finally:
            if self.process:
                await ai_completion_client._terminate_codex_process(self.process)
                self.process = None

    async def cancel(self, identifier):
        if not self.job or self.job['id'] != identifier:
            raise ValueError('安装任务已不存在，请刷新状态')
        if self.job['status'] != 'running':
            return self.public_job()
        if not self.job['cancellable']:
            raise ValueError('正在完成原子安装，请等待结果')
        self.cancelled.set()
        if self.process:
            from app.services.ai_completion_client import ai_completion_client
            await ai_completion_client._terminate_codex_process(self.process)
        self.job['message'] = '正在取消，下载连接关闭可能需要片刻；不会自动重试'
        return self.public_job()

    async def shutdown(self):
        if self.job and self.job['status'] == 'running':
            if self.job['cancellable']:
                await self.cancel(self.job['id'])
            if self.task:
                try:
                    await asyncio.wait_for(asyncio.shield(self.task), 25)
                except asyncio.TimeoutError:
                    pass


codex_setup_service = CodexSetupService()
