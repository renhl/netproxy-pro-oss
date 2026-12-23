"""AI runtime management. Installation/login require a loopback, same-origin capability."""
import asyncio
import hmac
import json
import secrets
import time
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.services.ai_completion_client import ai_completion_client
from app.services.ai_provider_service import ai_provider_service
from app.services.codex_runtime_service import codex_runtime_service as runtime
from app.services.codex_setup_service import codex_setup_service as setup

_token = secrets.token_urlsafe(32)
_api_catalogs = {}


def verify_access_origin(request: Request):
    client = request.client.host if request.client else ''
    if client not in {'127.0.0.1', '::1'}:
        raise HTTPException(403, '安装与登录管理仅允许当前电脑访问')
    if request.url.hostname not in {'127.0.0.1', 'localhost', '::1'}:
        raise HTTPException(403, '拒绝非本机 Host')
    origin = request.headers.get('origin') or request.headers.get('referer')
    if origin:
        try:
            parsed = urlparse(origin)
            expected = urlparse(str(request.url))
            actual_port = parsed.port or (443 if parsed.scheme == 'https' else 80)
            expected_port = expected.port or (443 if expected.scheme == 'https' else 80)
        except ValueError:
            raise HTTPException(403, '请求来源格式不正确') from None
        if (parsed.scheme, parsed.hostname, actual_port) != (expected.scheme, expected.hostname, expected_port):
            # Source-mode development is explicitly opt-in, never enabled in packaged apps.
            import os
            if os.environ.get('NETPROXY_DEV_UI_ORIGIN') != f'{parsed.scheme}://{parsed.netloc}':
                raise HTTPException(403, '请从应用本身打开 AI 接入管理')


def verify_access_token(request: Request):
    if not hmac.compare_digest(request.headers.get('x-netproxy-ai-access', ''), _token):
        raise HTTPException(403, 'AI 管理会话已失效，请重新打开设置')


router = APIRouter(prefix='/api/ai/access', tags=['AI 接入管理'], dependencies=[Depends(verify_access_origin)])


@router.get('/session')
async def session(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return {'success': True, 'data': {'token': _token}}


@router.get('/codex', dependencies=[Depends(verify_access_token)])
async def codex_status(runtime_id: str | None = None):
    try:
        rows = await asyncio.to_thread(runtime.runtimes)
        try:
            state = await asyncio.to_thread(runtime.status, runtime_id or None)
        except ValueError as exc:
            state = {'id': runtime_id, 'installed': False, 'ready': False, 'logged_in': False, 'message': str(exc)}
        return {'success': True, 'data': {'runtimes': rows, 'current': state, 'install': setup.plan(), 'job': setup.public_job()}}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class CatalogRequest(BaseModel):
    provider_id: int | None = None
    runtime_id: str | None = Field(default=None, max_length=64, pattern=r'^[a-f0-9]*$')
    refresh: bool = False


@router.get('/models', dependencies=[Depends(verify_access_token)])
async def get_models(payload: CatalogRequest = Depends(), db: Session = Depends(get_db)):
    return await models(payload, db)


@router.post('/models', dependencies=[Depends(verify_access_token)])
async def models(payload: CatalogRequest, db: Session = Depends(get_db)):
    provider = ai_provider_service.get_provider(db, payload.provider_id) if payload.provider_id else None
    if payload.provider_id and not provider:
        raise HTTPException(404, '接入配置已不存在')
    try:
        if provider is None or provider.provider_type == 'codex':
            data = await runtime.catalog(payload.runtime_id or (getattr(provider, 'runtime_id', None) if provider else None), payload.refresh)
        else:
            key = (provider.id, provider.base_url, provider.api_key, provider.updated_at)
            cached = _api_catalogs.get(key)
            if cached and not payload.refresh:
                data = {**cached, 'cached': True, 'stale': time.time() - cached['fetched_at'] > 300}
            else:
                data = await api_catalog(provider, cached)
                _api_catalogs.clear()
                _api_catalogs[key] = data
        return {'success': True, 'data': data}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


async def api_catalog(provider, cached=None):
    base = provider.base_url.rstrip('/')
    if base.endswith('/chat/completions'):
        base = base[:-len('/chat/completions')]
    headers = {'Authorization': f'Bearer {provider.api_key}'} if provider.api_key else {}
    try:
        async with httpx.AsyncClient(timeout=20, verify=ai_completion_client._ssl_verify(base), trust_env=False, follow_redirects=False) as client:
            async with client.stream('GET', base + '/models', headers=headers) as response:
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 8 * 1024 * 1024:
                        raise ValueError('模型目录响应过大')
        body = json.loads(raw)
        if not isinstance(body.get('data'), list):
            raise ValueError('服务商未提供兼容的模型目录')
        entries = {}
        for item in body['data'][:10000]:
            if isinstance(item, dict) and isinstance(item.get('id'), str) and 0 < len(item['id']) <= 160:
                identifier = item['id']
                entries[identifier] = {'id': identifier, 'name': item.get('name') or identifier, 'hidden': False, 'reasoning_efforts': []}
        return {'models': list(entries.values()), 'fetched_at': time.time(), 'cached': False, 'stale': False, 'source': '服务商 /models', 'warning': '目录不等于账号调用权限；不支持目录的服务商可手动填写模型 ID'}
    except Exception:
        if cached:
            return {**cached, 'cached': True, 'stale': True, 'warning': '刷新失败，正在显示旧目录；请检查网络和账号'}
        return {'models': [], 'fetched_at': None, 'cached': False, 'stale': True, 'source': '手动配置', 'warning': '无法获取目录，请检查地址、密钥或服务商支持情况；仍可手动填写模型 ID，未执行模型调用'}


class SetupRequest(BaseModel):
    action: str = Field(pattern='^(install|login)$')
    runtime_id: str | None = Field(default=None, max_length=64, pattern=r'^[a-f0-9]*$')
    confirmed: bool = False


@router.post('/setup', dependencies=[Depends(verify_access_token)])
async def start_setup(payload: SetupRequest):
    if not payload.confirmed:
        raise HTTPException(400, '请先确认安装来源或官方登录授权')
    try:
        return {'success': True, 'data': setup.start(payload.action, payload.runtime_id)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/setup', dependencies=[Depends(verify_access_token)])
async def get_setup(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return {'success': True, 'data': setup.public_job()}


@router.post('/setup/{identifier}/cancel', dependencies=[Depends(verify_access_token)])
async def cancel_setup(identifier: str):
    try:
        return {'success': True, 'data': await setup.cancel(identifier)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
