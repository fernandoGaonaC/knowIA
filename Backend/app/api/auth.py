import os
import secrets
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

load_dotenv(Path(__file__).resolve().parents[3] / ".env")

router = APIRouter(prefix="/auth/github", tags=["Auth"])

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_URL = "https://api.github.com"

STATE_COOKIE = "gh_oauth_state"
SESSION_COOKIE = "gh_session_token"
STATE_COOKIE_PATH = "/auth/github"
SESSION_COOKIE_PATH = "/"


def _github_credentials() -> tuple[str, str]:
    """Devuelve (client_id, client_secret) del mismo par de credenciales."""
    pares = (
        ("GITHUB_APP_CLIENT_ID", "GITHUB_APP_CLIENT_SECRET"),
        ("GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET"),
        ("CLIENT_ID", "CLIENT_SECRET"),
    )
    for variable_id, variable_secret in pares:
        client_id = (os.getenv(variable_id) or "").strip()
        client_secret = (os.getenv(variable_secret) or "").strip()
        if client_id and client_secret:
            return client_id, client_secret
    return "", ""


def _frontend_url() -> str:
    return (os.getenv("FRONTEND_URL") or "http://localhost:3000").strip().rstrip("/")


def _frontend_redirect_path() -> str:
    path = (os.getenv("FRONTEND_AUTH_REDIRECT") or "/").strip()
    return path if path.startswith("/") else f"/{path}"


def _redirect_uri(request: Request) -> str:
    """URL de callback registrada en la GitHub App.

    Si REDIRECT_URI no apunta al callback de este router se ignora y se deriva
    de la petición, para que funcione tanto en localhost como en Codespaces.
    """
    backend_url = (os.getenv("BACKEND_URL") or "").strip().rstrip("/")
    derived = (
        f"{backend_url}/auth/github/callback"
        if backend_url
        else str(request.url_for("github_callback"))
    )

    configured = (os.getenv("REDIRECT_URI") or "").strip()
    if not configured or urlparse(configured).path.rstrip("/") != "/auth/github/callback":
        return derived

    configured_parsed = urlparse(configured)
    derived_parsed = urlparse(derived)
    if configured_parsed.netloc == derived_parsed.netloc:
        return configured

    # Un REDIRECT_URI de localhost no sirve cuando la petición llega por un
    # dominio público (Codespaces, túnel, proxy, etc.).
    locales = {"localhost", "127.0.0.1"}
    if configured_parsed.hostname in locales and derived_parsed.hostname not in locales:
        return derived
    return configured


def _cookie_settings(request: Request) -> tuple[bool, str]:
    """Devuelve (secure, samesite) según el origen real del frontend/backend."""
    frontend = _frontend_url()
    secure = request.url.scheme == "https" or frontend.startswith("https://")
    frontend_host = urlparse(frontend).hostname or ""
    backend_host = request.url.hostname or ""
    cross_site = bool(frontend_host and backend_host and frontend_host != backend_host)
    # SameSite=None exige Secure; en localhost (http) se usa Lax.
    same_site = "none" if secure and cross_site else "lax"
    return secure, same_site


def _error_redirect(code: str) -> RedirectResponse:
    return RedirectResponse(url=f"{_frontend_url()}/login?error={quote(code)}")


def token_desde_cookies(cookies) -> str | None:
    token = cookies.get(SESSION_COOKIE)
    return token.strip() if token and token.strip() else None


@router.get("/login")
def github_login(request: Request):
    client_id, _ = _github_credentials()
    if not client_id:
        return _error_redirect("config")

    state = secrets.token_urlsafe(32)
    params = {
        "client_id": client_id,
        "redirect_uri": _redirect_uri(request),
        "state": state,
    }
    response = RedirectResponse(
        url=f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"
    )

    secure, same_site = _cookie_settings(request)
    response.set_cookie(
        key=STATE_COOKIE,
        value=state,
        max_age=600,
        path=STATE_COOKIE_PATH,
        httponly=True,
        samesite=same_site,
        secure=secure,
    )
    return response


@router.get("/callback", name="github_callback")
async def github_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    if error:
        return _error_redirect("denegado")

    saved_state = request.cookies.get(STATE_COOKIE)
    if not state or not saved_state or not secrets.compare_digest(saved_state, state):
        return _error_redirect("state")

    client_id, client_secret = _github_credentials()
    if not client_id or not client_secret:
        return _error_redirect("config")
    if not code:
        return _error_redirect("codigo")

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            token_res = await client.post(
                GITHUB_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "redirect_uri": _redirect_uri(request),
                },
                headers={
                    "Accept": "application/json",
                    "User-Agent": "knowIA",
                },
            )
            token_res.raise_for_status()
            token_data = token_res.json()
            access_token = token_data.get("access_token")

            if not access_token:
                return _error_redirect("token")

            user_res = await client.get(
                f"{GITHUB_API_URL}/user",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "knowIA",
                },
            )
            user_res.raise_for_status()
    except (httpx.HTTPError, ValueError):
        return _error_redirect("conexion")

    try:
        expires_in = int(token_data.get("expires_in") or 28800)
    except (TypeError, ValueError):
        expires_in = 28800

    response = RedirectResponse(
        url=f"{_frontend_url()}{_frontend_redirect_path()}"
    )

    secure, same_site = _cookie_settings(request)
    response.delete_cookie(
        key=STATE_COOKIE,
        path=STATE_COOKIE_PATH,
        samesite=same_site,
        secure=secure,
    )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=access_token,
        max_age=expires_in,
        path=SESSION_COOKIE_PATH,
        httponly=True,
        samesite=same_site,
        secure=secure,
    )

    # El perfil se consulta con /me; no se expone el token al navegador.
    return response


@router.get("/me")
async def github_me(request: Request):
    token = token_desde_cookies(request.cookies)
    if not token:
        return {"autenticado": False, "usuario": None}

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{GITHUB_API_URL}/user",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "knowIA",
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail="No se pudo verificar la sesión con GitHub.",
        ) from exc

    if response.status_code == 401:
        result = JSONResponse({"autenticado": False, "usuario": None})
        result.delete_cookie(
            key=SESSION_COOKIE,
            path=SESSION_COOKIE_PATH,
        )
        return result
    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail="GitHub no devolvió el perfil de la sesión.",
        )

    data = response.json()
    return {
        "autenticado": True,
        "usuario": {
            "login": data.get("login"),
            "nombre": data.get("name") or data.get("login"),
            "avatar_url": data.get("avatar_url"),
        },
    }


@router.post("/logout")
def github_logout():
    result = JSONResponse({"ok": True})
    result.delete_cookie(key=SESSION_COOKIE, path=SESSION_COOKIE_PATH)
    result.delete_cookie(key=STATE_COOKIE, path=STATE_COOKIE_PATH)
    return result


def obtener_token_activo(request: Request) -> str:
    """Dependencia para endpoints HTTP protegidos."""
    token = token_desde_cookies(request.cookies)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Sesión expirada o no iniciada. Ingresa nuevamente con GitHub.",
        )
    return token
