"""Private remote storage. The default provider remains Supabase."""

import os
import re

import httpx
from fastapi import HTTPException

from . import cloud
from .cloud import BUCKET

PHOTO_KEY = re.compile(r"[0-9a-f]{36}\.(?:jpg|png)")
LIST_PAGE_SIZE = 100


def bucket_name():
    if cloud.AWS:
        return os.environ["PPA_S3_BUCKET"]
    return "ppadeon-demo-private" if cloud.DEMO_POSTGRES else BUCKET


def _connection():
    if cloud.DEMO_POSTGRES:
        from .chatbot import _setting

        secret = _setting("SUPABASE_SECRET_KEY")
        url = _setting("SUPABASE_URL").rstrip("/")
        if not secret or not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url):
            raise RuntimeError("Configure the Supabase demo Storage connection")
    else:
        secret, url = os.environ["SUPABASE_SECRET_KEY"], os.environ["SUPABASE_URL"]
    return url.rstrip("/") + "/storage/v1/", secret


def _check_response(response):
    if response.status_code == 404:
        raise HTTPException(404, "사진을 찾을 수 없습니다.")
    if not response.is_success:
        raise HTTPException(502, "사진 저장소 요청이 실패했습니다.")


def _request(method, path, **kwargs):
    base_url, secret = _connection()
    headers = {"apikey": secret, **kwargs.pop("headers", {})}
    try:
        response = httpx.request(
            method,
            base_url + path,
            headers=headers,
            timeout=18.0,
            follow_redirects=False,
            **kwargs,
        )
    except httpx.HTTPError:
        raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None
    _check_response(response)
    return response


def check_bucket():
    if cloud.AWS:
        from .aws_store import store
        return store().check()
    name = bucket_name()
    bucket = _request("GET", f"bucket/{name}").json()
    if bucket.get("public") is not False or bucket.get("id") != name:
        raise RuntimeError("Use a private Supabase bucket named " + name)


def content_type(key):
    if not PHOTO_KEY.fullmatch(key):
        raise HTTPException(404, "사진을 찾을 수 없습니다.")
    return "image/png" if key.endswith(".png") else "image/jpeg"


def list_root_objects():
    if cloud.AWS:
        from .aws_store import store
        yield from store().photos()
        return
    offset = 0
    seen = set()
    while True:
        page = _request(
            "POST",
            f"object/list/{bucket_name()}",
            json={
                "prefix": "",
                "limit": LIST_PAGE_SIZE,
                "offset": offset,
                "sortBy": {"column": "name", "order": "asc"},
            },
        ).json()
        if not isinstance(page, list) or len(page) > LIST_PAGE_SIZE:
            raise ValueError("Storage object listing returned an invalid page")
        for item in page:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("name"), str)
                or "id" not in item
            ):
                raise ValueError("Storage object listing returned an invalid entry")
            if item["name"] in seen:
                raise ValueError("Storage object listing changed during pagination")
            seen.add(item["name"])
            if item["id"] is not None:
                yield item
        if len(page) < LIST_PAGE_SIZE:
            return
        offset += len(page)


def put(key, raw):
    if cloud.AWS:
        from .aws_store import store
        return store().put("photos/" + key, raw, content_type(key))
    _request(
        "POST",
        f"object/{bucket_name()}/{key}",
        headers={"Content-Type": content_type(key), "x-upsert": "false"},
        content=raw,
    )


def put_or_reuse(key, raw):
    try:
        put(key, raw)
    except HTTPException as write_error:
        if write_error.status_code not in (502, 503):
            raise
        # The original request may have written the object before losing its response.
        try:
            existing = get(key)
        except HTTPException:
            raise write_error from None
        if existing != raw:
            raise HTTPException(409, "기존 저장 파일과 업로드한 사진이 일치하지 않습니다.") from None
        return True
    return False


def get(key):
    expected = content_type(key)
    if cloud.AWS:
        from .aws_store import store
        return store().read("photos/" + key, expected)
    base_url, secret = _connection()
    try:
        with httpx.stream(
            "GET",
            base_url + f"object/authenticated/{bucket_name()}/{key}",
            headers={"apikey": secret},
            timeout=18.0,
            follow_redirects=False,
        ) as response:
            _check_response(response)
            if response.headers.get("content-type", "").split(";")[0] != expected:
                raise HTTPException(502, "사진 형식을 확인할 수 없습니다.")
            # Keep the bytes with the caller, rather than caching them on the HTTP response.
            return b"".join(response.iter_bytes())
    except httpx.HTTPError:
        raise HTTPException(503, "사진 저장소에 연결할 수 없습니다.") from None


def delete(key):
    content_type(key)
    if cloud.AWS:
        from .aws_store import store
        return store().remove_photo(key)
    _request("DELETE", f"object/{bucket_name()}", json={"prefixes": [key]})
