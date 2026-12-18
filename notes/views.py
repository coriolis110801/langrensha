"""仅本机。模板 notes/index.html 由 WP04 提供。"""

import json
from pathlib import Path

from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.template import Context, Engine
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from notes import db, insights, service

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_NAME = "notes/index.html"
_LOCALHOSTS = {"127.0.0.1", "::1"}
_engine = None


def _local(request):
    return request.META.get("REMOTE_ADDR") in _LOCALHOSTS


def _templates():
    global _engine
    if _engine is None:
        _engine = Engine(dirs=[str(ROOT / "notes" / "templates")])
    return _engine


def _json(body, status=200):
    return HttpResponse(body, status=status, content_type="application/json; charset=utf-8")


def _denied():
    return _json(service._fail("仅限本机"), 403)


def _query_game_id(request, *, required):
    raw = request.GET.get("game_id")
    if raw is None or raw == "":
        if required:
            raise db.ApiError("缺少 game_id")
        return None
    if not str(raw).isdigit():
        raise db.ApiError("game_id 无效")
    return int(raw)


@require_GET
@ensure_csrf_cookie
def index(request):
    if not _local(request):
        return HttpResponse(status=403)
    token = get_token(request)
    template = _templates().get_template(TEMPLATE_NAME)
    html = template.render(Context({"csrf_token": token}))
    return HttpResponse(html)


@require_GET
def state(request):
    if not _local(request):
        return _denied()
    try:
        game_id = _query_game_id(request, required=False)
        body = service.state(game_id, request.headers.get("X-Review-Token"))
    except db.ApiError as exc:
        return _json(service._fail(exc.message), exc.status)
    return _json(body)


@require_POST
def action(request):
    if not _local(request):
        return _denied()
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        payload = None
    status, body = service.handle(payload)
    return _json(body, status)


@never_cache
@require_POST
def vision(request):
    if not _local(request):
        return _denied()
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):
        return _json(service._fail("请求体须为 JSON 对象"), 400)
    try:
        result = service.speaker.handle(payload)
    except db.ApiError as exc:
        return _json(service._fail(exc.message), exc.status)
    return _json(service._dumps({"ok": True, **result}))


@never_cache
@require_POST
def analysis(request):
    if not _local(request):
        return _denied()
    if request.content_type != "application/json":
        return _json(service._fail("请求体须为 JSON 对象"), 400)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):
        return _json(service._fail("请求体须为 JSON 对象"), 400)
    try:
        result = insights.manager.handle(payload)
    except db.ApiError as exc:
        return _json(service._fail(exc.message), exc.status)
    return _json(service._dumps({"ok": True, **result}))


@require_GET
def export(request):
    if not _local(request):
        return _denied()
    try:
        game_id = _query_game_id(request, required=True)
        text = service.export_text(game_id)
    except db.ApiError as exc:
        return _json(service._fail(exc.message), exc.status)
    response = HttpResponse(text, content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="notes-{game_id}.md"'
    return response
