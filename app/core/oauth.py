from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status


@dataclass
class OAuthProvider:
    name: str
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    scope: str
    redirect_uri: str


def build_authorization_url(provider: OAuthProvider, state: str) -> str:
    params = {
        "response_type": "code",
        "client_id": provider.client_id,
        "redirect_uri": provider.redirect_uri,
        "scope": provider.scope,
        "state": state,
    }
    return f"{provider.authorize_url}?{urlencode(params)}"


async def exchange_code_for_access_token(provider: OAuthProvider, code: str) -> str:
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": provider.redirect_uri,
        "client_id": provider.client_id,
        "client_secret": provider.client_secret,
    }
    headers = {"Accept": "application/json"}

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(provider.token_url, data=payload, headers=headers)

    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth token exchange failed for provider '{provider.name}'",
        )

    token_payload = response.json()
    access_token = token_payload.get("access_token")

    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth token response missing access_token for provider '{provider.name}'",
        )

    return access_token


async def fetch_userinfo(provider: OAuthProvider, access_token: str) -> dict:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(provider.userinfo_url, headers=headers)

    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth userinfo retrieval failed for provider '{provider.name}'",
        )

    return response.json()
