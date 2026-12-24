"""Server-side access to a private Supabase Storage bucket."""

import os
import re

import httpx
from fastapi import HTTPException

from .cloud import BUCKET


def _request(method, path, **kwargs):
    headers = {"apikey": os.environ["SUPABASE_SECRET_KEY"], **kwargs.pop("headers", {})}
    try:
        response = httpx.request(
            method,
            os.environ["SUPABASE_URL"] + "/storage/v1/" + path,
            headers=headers,
            timeout=18.0,
            follow_redirects=False,
            **kwargs,
        )
    except httpx.HTTPError:
        raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None
    if response.status_code == 404:
        raise HTTPException(404, "사진을 찾을 수 없습니다.")
    if not response.is_success:
        raise HTTPException(502, "사진 저장소 요청이 실패했습니다.")
    return response


def check_bucket():
    bucket = _request("GET", f"bucket/{BUCKET}").json()
    if bucket.get("public") is not False or bucket.get("id") != BUCKET:
        raise RuntimeError("Use a private Supabase bucket named " + BUCKET)


def content_type(key):
    if not re.fullmatch(r"[0-9a-f]{36}\.(jpg|png)", key):
        raise HTTPException(404, "사진을 찾을 수 없습니다.")
    return "image/png" if key.endswith(".png") else "image/jpeg"


def put(key, raw):
    _request(
        "POST",
        f"object/{BUCKET}/{key}",
        headers={"Content-Type": content_type(key), "x-upsert": "false"},
        content=raw,
    )


def get(key):
    expected = content_type(key)
    result = _request("GET", f"object/authenticated/{BUCKET}/{key}")
    if result.headers.get("content-type", "").split(";")[0] != expected:
        raise HTTPException(502, "사진 형식을 확인할 수 없습니다.")
    return result.content
