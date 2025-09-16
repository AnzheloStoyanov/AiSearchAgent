from dotenv import load_dotenv
import os
import requests
from urllib.parse import quote_plus
from snapshot_operations import poll_snapshot_status, download_snapshot
from typing import Any, Dict, List, Optional, Union

load_dotenv()

API_BASE = "https://api.brightdata.com"

def _api_key() -> str:
    key = os.getenv("BRIGHTDATA_API_KEY")  # <-- единно име
    if not key:
        raise RuntimeError("Missing BRIGHTDATA_API_KEY in environment")
    return key

def _headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

def _make_api_request(url: str, method: str = "POST", **kwargs) -> Optional[Union[dict, list]]:
    try:
        if "headers" in kwargs:
            # не пренаписвай Authorization отвън
            kwargs["headers"].update(_headers())
        else:
            kwargs["headers"] = _headers()

        timeout = kwargs.pop("timeout", 60)
        if method.upper() == "GET":
            resp = requests.get(url, timeout=timeout, **kwargs)
        else:
            resp = requests.post(url, timeout=timeout, **kwargs)

        resp.raise_for_status()
        # Някои Bright Data endpoints връщат празен body
        if not resp.content:
            return None
        return resp.json()
    except requests.exceptions.RequestException as e:
        print(f"API request error: {e}")
        return None
    except Exception as e:
        print(f"Unexpected error: {e}")
        return None

# ------------- SERP -------------
def serp_search(query: str, engine: str = "google"):
    if engine == "google":
        base_url = "https://www.google.com/search"
    elif engine == "bing":
        base_url = "https://www.bing.com/search"
    else:
        raise ValueError(f"Unsupported search engine: {engine}")

    url = f"{API_BASE}/request"
    payload = {
        "zone": "serp_api1",
        "url": f"{base_url}?q={quote_plus(query)}&brd_json=1",
        "format": "raw",
    }

    full_response = _make_api_request(url, json=payload)
    if not full_response or not isinstance(full_response, dict):
        return None

    return {
        "knowledge": full_response.get("knowledge", {}),
        "organic": full_response.get("organic", []),
    }

# ------------- SNAPSHOT TRIGGER + DOWNLOAD -------------
def _trigger_and_download_snapshot(trigger_url: str, params: dict, data: list, *, operation_name: str = "operation"):
    trigger_result = _make_api_request(trigger_url, params=params, json=data)
    if not trigger_result or not isinstance(trigger_result, dict):
        print(f"[{operation_name}] No trigger_result")
        return None

    snapshot_id = trigger_result.get("snapshot_id")
    if not snapshot_id:
        print(f"[{operation_name}] Missing snapshot_id in trigger_result: {trigger_result}")
        return None

    if not poll_snapshot_status(snapshot_id):
        print(f"[{operation_name}] Snapshot not ready in time")
        return None

    raw_data = download_snapshot(snapshot_id)
    return raw_data

# ------------- REDDIT DISCOVER -------------
def reddit_search_api(keyword: str, date: str = "All time", sort_by: str = "Hot", num_of_posts: int = 75,
                      dataset_id: str = "gd_lvz8ah06191smkebj4"):
    trigger_url = f"{API_BASE}/datasets/v3/trigger"

    params = {
        "dataset_id": dataset_id,
        "include_errors": "true",
        "type": "discover_new",
        "discover_by": "keyword",
    }

    data = [{
        "keyword": keyword,
        "date": date,
        "sort_by": sort_by,
        "num_of_posts": num_of_posts,
    }]

    raw_data = _trigger_and_download_snapshot(trigger_url, params, data, operation_name="reddit")
    if not raw_data:
        return None

    # ---- Нормализирай контейнера (може да е list или dict с ключове results/data/items/entries)
    items: Any = raw_data
    if isinstance(raw_data, dict):
        for key in ("results", "data", "items", "entries"):
            if key in raw_data and isinstance(raw_data[key], list):
                items = raw_data[key]
                break

    if not isinstance(items, list):
        print(f"[reddit] Unexpected payload type: {type(items)}")
        print(f"[reddit] Payload preview: {str(items)[:300]}")
        return None

    if items:
        print(f"[reddit] sample type: {type(items[0])}")
        print(f"[reddit] sample value: {str(items[0])[:300]}")

    parsed_data: List[Dict[str, str]] = []

    def _pick(d: Dict[str, Any], *paths: str) -> str:
        for p in paths:
            # поддържа вложени ключове "a.b.c"
            cur = d
            ok = True
            for part in p.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    ok = False
                    break
            if ok and cur:
                return str(cur)
        return ""

    for post in items:
        if isinstance(post, dict):
            title = _pick(post,
                          "title", "data.title", "post.title", "headline", "attributes.title")
            url = _pick(post,
                        "url", "link", "data.url", "post.url", "attributes.url")
            if title or url:
                parsed_data.append({"title": title[:300], "url": url})
        elif isinstance(post, str):
            parsed_data.append({"title": post[:300], "url": ""})
        else:
            # непознат тип – пропусни
            continue

    return {"parsed_posts": parsed_data, "total_found": len(parsed_data)}

# ------------- REDDIT COMMENTS -------------
def reddit_post_retrieval(urls: List[str], days_back: int = 10, load_all_replies: bool = False, comment_limit: str = ""):
    if not urls:
        return None

    trigger_url = f"{API_BASE}/datasets/v3/trigger"
    params = {
        "dataset_id": "gd_lvzdpsdlw09j6t702",
        "include_errors": "true",
    }
    data = [{
        "url": url,
        "days_back": days_back,
        "load_all_replies": load_all_replies,
        "comment_limit": comment_limit,
    } for url in urls]

    raw_data = _trigger_and_download_snapshot(trigger_url, params, data, operation_name="reddit comments")
    if not raw_data:
        return None

    parsed_comments: List[Dict[str, Any]] = []
    for c in raw_data if isinstance(raw_data, list) else []:
        if not isinstance(c, dict):
            continue
        parsed_comments.append({
            "comment_id": c.get("comment_id"),
            "content": c.get("content"),
            "date": c.get("date"),
            "parent_comment_id": c.get("parent_comment_id"),
            "post_title": c.get("post_title"),
        })

    return {"comments": parsed_comments, "total_found": len(parsed_comments)}
