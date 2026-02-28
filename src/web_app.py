#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Web app for transcript-to-legal-note conversion."""

from __future__ import annotations

import argparse
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import shutil
from typing import Dict, Tuple, Union
from urllib.parse import parse_qs, quote, unquote, urlparse
import uuid

from legal_note_structurer import structure_note


ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
ARCHIVE_DIR = ROOT_DIR / "knowledge_base"
INDEX_FILE = ARCHIVE_DIR / "_archive_index.json"


def _validate_payload(raw_body: bytes) -> Tuple[bool, Union[str, Dict[str, object]]]:
    if not raw_body:
        return False, "请求体为空。"
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError:
        return False, "请求体不是合法 JSON。"

    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return False, "字段 text 不能为空字符串。"

    auto_archive = payload.get("auto_archive", True)
    if isinstance(auto_archive, str):
        auto_archive = auto_archive.strip().lower() in {"1", "true", "yes", "on"}
    if not isinstance(auto_archive, bool):
        return False, "字段 auto_archive 必须是布尔值。"
    return True, {"text": text.strip(), "auto_archive": auto_archive}


def _safe_file_stem(title: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|]+', "_", title).strip(" .")
    return (stem or "法律文档")[:80]


def _compact_text(text: str) -> str:
    compact = re.sub(r"\s+", "", text or "")
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", compact)


def _to_rel(path: Path) -> str:
    return str(path.relative_to(ROOT_DIR)).replace("\\", "/")


def _to_abs(rel_path: str) -> Path:
    return ROOT_DIR / Path(rel_path)


def _load_index() -> Dict[str, object]:
    if INDEX_FILE.exists():
        try:
            data = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("documents"), list):
                return data
        except json.JSONDecodeError:
            pass
    return {"documents": []}


def _save_index(index: Dict[str, object]) -> None:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")


def _archive_url_from_relpath(rel_path: str) -> str:
    if not rel_path:
        return ""
    normalized = rel_path.replace("\\", "/")
    return f"/archives/{quote(normalized, safe='/')}"


def _resolve_under_root(rel_path: str) -> Path | None:
    if not rel_path:
        return None
    target = (ROOT_DIR / Path(rel_path)).resolve()
    root = ROOT_DIR.resolve()
    if not str(target).startswith(str(root)):
        return None
    return target


def _build_history_items() -> Dict[str, object]:
    index = _load_index()
    documents = index.get("documents", [])
    id_to_doc = {str(item.get("doc_id", "")): item for item in documents}
    child_count_map: Dict[str, int] = {}
    for item in documents:
        parent_id = str(item.get("parent_id", ""))
        if parent_id:
            child_count_map[parent_id] = child_count_map.get(parent_id, 0) + 1

    def _depth(item: Dict[str, object]) -> int:
        depth = 0
        seen = set()
        parent_id = str(item.get("parent_id", ""))
        while parent_id and parent_id in id_to_doc and parent_id not in seen and depth < 12:
            seen.add(parent_id)
            parent = id_to_doc[parent_id]
            parent_id = str(parent.get("parent_id", ""))
            depth += 1
        return depth

    items = []
    for doc in documents:
        file_path = str(doc.get("file_path", "")).replace("\\", "/")
        parent_id = str(doc.get("parent_id", ""))
        parent_title = str(id_to_doc.get(parent_id, {}).get("title", "")) if parent_id else ""
        exists = bool(file_path and (ROOT_DIR / file_path).exists())
        items.append(
            {
                "doc_id": str(doc.get("doc_id", "")),
                "title": str(doc.get("title", "未命名文档")),
                "content_type": str(doc.get("content_type", "")),
                "domain": str(doc.get("domain", "")),
                "category": str(doc.get("category", "")),
                "created_at": str(doc.get("created_at", "")),
                "updated_at": str(doc.get("updated_at", "")),
                "parent_id": parent_id,
                "parent_title": parent_title,
                "has_children": bool(child_count_map.get(str(doc.get("doc_id", "")), 0)),
                "depth": _depth(doc),
                "file_path": file_path,
                "archive_url": _archive_url_from_relpath(file_path),
                "exists": exists,
            }
        )

    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    stats = {
        "total": len(items),
        "root_count": sum(1 for item in items if not item.get("parent_id")),
        "child_count": sum(1 for item in items if item.get("parent_id")),
        "missing_count": sum(1 for item in items if not item.get("exists")),
    }
    return {"items": items, "stats": stats}


def _find_parent_entry(
    documents: list,
    *,
    content_type: str,
    domain: str,
    raw_text_compact: str,
) -> Dict[str, object] | None:
    candidates = []
    for item in documents:
        if item.get("content_type") != content_type or item.get("domain") != domain:
            continue
        candidate_text = str(item.get("raw_text_compact", ""))
        if not candidate_text or candidate_text == raw_text_compact:
            continue
        if raw_text_compact and raw_text_compact in candidate_text:
            candidates.append((len(candidate_text), item))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]


def _unique_child_node(parent_node: Path, node_name: str) -> Path:
    target = parent_node / "children" / node_name
    if not target.exists():
        return target
    suffix = 1
    while True:
        with_suffix = parent_node / "children" / f"{node_name}_{suffix}"
        if not with_suffix.exists():
            return with_suffix
        suffix += 1


def _reparent_contained_roots(new_entry: Dict[str, object], documents: list) -> int:
    new_text = str(new_entry.get("raw_text_compact", ""))
    content_type = str(new_entry.get("content_type", ""))
    domain = str(new_entry.get("domain", ""))
    moved_count = 0

    for item in documents:
        if item.get("doc_id") == new_entry.get("doc_id"):
            continue
        if item.get("content_type") != content_type or item.get("domain") != domain:
            continue
        if str(item.get("parent_id", "")):
            continue

        item_text = str(item.get("raw_text_compact", ""))
        if not item_text or item_text == new_text:
            continue
        if item_text not in new_text:
            continue

        # Keep historical files in place and only update archive relationship.
        item["parent_id"] = str(new_entry["doc_id"])
        moved_count += 1
    return moved_count


def _archive_note(note: Dict[str, object]) -> Tuple[Path, Dict[str, object]]:
    generated_at = datetime.now()
    month_dir = generated_at.strftime("%Y-%m")
    doc_id = f"{generated_at.strftime('%Y%m%d%H%M%S%f')}_{uuid.uuid4().hex[:4]}"

    content_type = str(note.get("content_type", "输入知识"))
    domain = str(note.get("domain", "法理"))
    title = str(note.get("title", "法律文档"))
    raw_text_compact = _compact_text(str(note.get("raw_text", "")))

    index = _load_index()
    documents = index["documents"]
    parent_entry = _find_parent_entry(
        documents,
        content_type=content_type,
        domain=domain,
        raw_text_compact=raw_text_compact,
    )

    node_name = f"{doc_id}_{_safe_file_stem(title)}"
    if parent_entry:
        parent_node_abs = _to_abs(str(parent_entry["node_dir"]))
        target_node = _unique_child_node(parent_node_abs, node_name)
    else:
        target_node = ARCHIVE_DIR / content_type / domain / month_dir / node_name

    target_node.mkdir(parents=True, exist_ok=True)
    target_file = target_node / "note.txt"
    target_file.write_text(str(note.get("document", "")), encoding="utf-8")

    entry: Dict[str, object] = {
        "doc_id": doc_id,
        "title": title,
        "content_type": content_type,
        "domain": domain,
        "category": str(note.get("category", "")),
        "created_at": generated_at.strftime("%Y-%m-%d %H:%M:%S"),
        "parent_id": str(parent_entry["doc_id"]) if parent_entry else "",
        "node_dir": _to_rel(target_node),
        "file_path": _to_rel(target_file),
        "raw_text_compact": raw_text_compact,
    }
    documents.append(entry)
    moved_children = _reparent_contained_roots(entry, documents)
    _save_index(index)

    relation: Dict[str, object] = {
        "parent_title": str(parent_entry["title"]) if parent_entry else "",
        "relation_type": "child_of_existing" if parent_entry else "root_document",
        "included_children_count": moved_children,
    }
    return target_file, relation


def _validate_doc_update_payload(raw_body: bytes) -> Tuple[bool, Union[str, Dict[str, str]]]:
    if not raw_body:
        return False, "请求体为空。"
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except json.JSONDecodeError:
        return False, "请求体不是合法 JSON。"
    if not isinstance(payload, dict):
        return False, "请求体必须是 JSON 对象。"

    doc_id = str(payload.get("doc_id", "")).strip()
    if not doc_id:
        return False, "字段 doc_id 不能为空。"

    content = payload.get("content")
    if not isinstance(content, str):
        return False, "字段 content 必须是字符串。"

    title = str(payload.get("title", "")).strip() or "未命名文档"
    content_type = str(payload.get("content_type", "")).strip() or "输入知识"
    domain = str(payload.get("domain", "")).strip() or "法理"
    category = str(payload.get("category", "")).strip() or f"{domain}/{content_type}"
    return True, {
        "doc_id": doc_id,
        "title": title,
        "content": content,
        "content_type": content_type,
        "domain": domain,
        "category": category,
    }


def _update_document(payload: Dict[str, str]) -> Tuple[bool, Union[str, Dict[str, object]]]:
    index = _load_index()
    documents = index.get("documents", [])
    id_to_doc = {str(item.get("doc_id", "")): item for item in documents}
    doc_id = payload["doc_id"]
    target = id_to_doc.get(doc_id)
    if not target:
        return False, "文档不存在。"

    file_path = str(target.get("file_path", ""))
    target_file = _resolve_under_root(file_path)
    if target_file is None:
        return False, "文档路径无效。"

    target_file.parent.mkdir(parents=True, exist_ok=True)
    target_file.write_text(payload["content"], encoding="utf-8")

    target["title"] = payload["title"]
    target["content_type"] = payload["content_type"]
    target["domain"] = payload["domain"]
    target["category"] = payload["category"]
    target["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    target["raw_text_compact"] = _compact_text(payload["content"])

    parent_id = str(target.get("parent_id", ""))
    if parent_id and parent_id in id_to_doc:
        parent = id_to_doc[parent_id]
        if str(parent.get("content_type", "")) != payload["content_type"] or str(parent.get("domain", "")) != payload["domain"]:
            target["parent_id"] = ""

    _save_index(index)
    data = _build_history_items()
    updated_item = next((item for item in data["items"] if item.get("doc_id") == doc_id), None)
    return True, {
        "item": updated_item,
        "stats": data["stats"],
    }


def _collect_descendants(documents: list, root_doc_id: str) -> set[str]:
    children_map: Dict[str, list[str]] = {}
    for item in documents:
        parent_id = str(item.get("parent_id", ""))
        doc_id = str(item.get("doc_id", ""))
        if parent_id and doc_id:
            children_map.setdefault(parent_id, []).append(doc_id)

    stack = [root_doc_id]
    result: set[str] = set()
    while stack:
        current = stack.pop()
        if current in result:
            continue
        result.add(current)
        stack.extend(children_map.get(current, []))
    return result


def _delete_document(doc_id: str) -> Tuple[bool, Union[str, Dict[str, object]]]:
    index = _load_index()
    documents = index.get("documents", [])
    id_to_doc = {str(item.get("doc_id", "")): item for item in documents}
    if doc_id not in id_to_doc:
        return False, "文档不存在。"

    delete_ids = _collect_descendants(documents, doc_id)
    delete_node_dirs = {
        str(id_to_doc[item_id].get("node_dir", ""))
        for item_id in delete_ids
        if str(id_to_doc[item_id].get("node_dir", "")).strip()
    }
    delete_file_paths = {
        str(id_to_doc[item_id].get("file_path", ""))
        for item_id in delete_ids
        if str(id_to_doc[item_id].get("file_path", "")).strip()
    }

    remaining = [item for item in documents if str(item.get("doc_id", "")) not in delete_ids]
    for item in remaining:
        if str(item.get("parent_id", "")) in delete_ids:
            item["parent_id"] = ""
    index["documents"] = remaining
    _save_index(index)

    for node_dir in sorted(delete_node_dirs, key=len, reverse=True):
        target = _resolve_under_root(node_dir)
        if target is None:
            continue
        if target.exists() and target.is_dir():
            shutil.rmtree(target, ignore_errors=True)

    for file_path in delete_file_paths:
        target = _resolve_under_root(file_path)
        if target is None:
            continue
        if target.exists() and target.is_file():
            try:
                target.unlink()
            except OSError:
                pass

    data = _build_history_items()
    return True, {
        "deleted_count": len(delete_ids),
        "stats": data["stats"],
    }


class AppRequestHandler(SimpleHTTPRequestHandler):
    """Serve static frontend and transcript structuring API."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def end_headers(self) -> None:
        # Avoid stale frontend cache after rapid local iterations.
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_request_body(self) -> Tuple[bool, Union[str, bytes]]:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return False, "无效 Content-Length。"

        if content_length <= 0:
            return False, "请求体为空。"
        if content_length > 2_000_000:
            return False, "请求体过大，请控制在 2MB 内。"
        return True, self.rfile.read(content_length)

    def _serve_history_api(self) -> bool:
        parsed = urlparse(self.path)
        if parsed.path != "/api/history":
            return False

        data = _build_history_items()
        params = parse_qs(parsed.query)
        query = params.get("q", [""])[0].strip().lower()
        domain = params.get("domain", [""])[0].strip()
        content_type = params.get("content_type", [""])[0].strip()
        only_missing = params.get("only_missing", ["0"])[0].strip().lower() in {"1", "true", "yes", "on"}

        items = data["items"]
        if domain:
            items = [item for item in items if item.get("domain") == domain]
        if content_type:
            items = [item for item in items if item.get("content_type") == content_type]
        if only_missing:
            items = [item for item in items if not item.get("exists")]
        if query:
            items = [
                item
                for item in items
                if query
                in " ".join(
                    [
                        str(item.get("title", "")),
                        str(item.get("category", "")),
                        str(item.get("domain", "")),
                        str(item.get("content_type", "")),
                        str(item.get("created_at", "")),
                        str(item.get("parent_title", "")),
                    ]
                ).lower()
            ]

        domains = sorted({str(item.get("domain", "")) for item in data["items"] if item.get("domain")})
        content_types = sorted(
            {str(item.get("content_type", "")) for item in data["items"] if item.get("content_type")}
        )
        self._send_json(
            {
                "items": items,
                "stats": data["stats"],
                "filters": {
                    "domains": domains,
                    "content_types": content_types,
                },
            }
        )
        return True

    def _serve_history_doc_update_api(self, raw_body: bytes) -> bool:
        parsed = urlparse(self.path)
        if parsed.path != "/api/history/doc":
            return False

        ok, payload = _validate_doc_update_payload(raw_body)
        if not ok:
            self._send_json({"error": str(payload)}, status=HTTPStatus.BAD_REQUEST)
            return True

        ok, result = _update_document(payload)
        if not ok:
            self._send_json({"error": str(result)}, status=HTTPStatus.NOT_FOUND)
            return True

        self._send_json(
            {
                "ok": True,
                "item": result.get("item"),
                "stats": result.get("stats"),
            },
            status=HTTPStatus.OK,
        )
        return True

    def _serve_history_doc_delete_api(self) -> bool:
        parsed = urlparse(self.path)
        if parsed.path != "/api/history/doc":
            return False

        doc_id = parse_qs(parsed.query).get("doc_id", [""])[0].strip()
        if not doc_id:
            self._send_json({"error": "缺少 doc_id 参数。"}, status=HTTPStatus.BAD_REQUEST)
            return True

        ok, result = _delete_document(doc_id)
        if not ok:
            self._send_json({"error": str(result)}, status=HTTPStatus.NOT_FOUND)
            return True

        self._send_json(
            {
                "ok": True,
                "deleted_count": result.get("deleted_count", 0),
                "stats": result.get("stats"),
            },
            status=HTTPStatus.OK,
        )
        return True

    def _serve_archive_file(self) -> bool:
        raw_path = self.path.split("?", 1)[0].split("#", 1)[0]
        if not raw_path.startswith("/archives/"):
            return False

        rel_part = unquote(raw_path[len("/archives/"):]).lstrip("/")
        target = _resolve_under_root(rel_part)
        if target is None:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return True
        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return True

        content_type, _ = mimetypes.guess_type(str(target))
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type or 'text/plain'}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return True

    def do_GET(self) -> None:
        if self._serve_history_api():
            return

        raw_path = self.path.split("?", 1)[0].split("#", 1)[0]
        if raw_path in {"/history", "/history/"}:
            self.path = "/history.html"
            return super().do_GET()

        if self._serve_archive_file():
            return
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/structure":
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return

        ok_body, raw_body_or_error = self._read_request_body()
        if not ok_body:
            self._send_json({"error": str(raw_body_or_error)}, status=HTTPStatus.BAD_REQUEST)
            return

        raw_body = raw_body_or_error
        ok, result = _validate_payload(raw_body)
        if not ok:
            self._send_json({"error": str(result)}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            text = str(result["text"])
            auto_archive = bool(result["auto_archive"])
            note = structure_note(text)

            archive_path = ""
            relation: Dict[str, object] = {
                "parent_title": "",
                "relation_type": "not_archived",
                "included_children_count": 0,
            }
            if auto_archive:
                archived_file, relation = _archive_note(note)
                archive_path = str(archived_file.relative_to(ROOT_DIR)).replace("\\", "/")
            archive_url = _archive_url_from_relpath(archive_path)

            self._send_json(
                {
                    "title": note["title"],
                    "document": note["document"],
                    "content_type": note["content_type"],
                    "domain": note["domain"],
                    "subtopics": note["subtopics"],
                    "category": note["category"],
                    "archive_path": archive_path,
                    "archive_url": archive_url,
                    "archive_saved": auto_archive,
                    "archive_relation": relation,
                },
                status=HTTPStatus.OK,
            )
        except Exception as exc:
            self._send_json({"error": f"处理失败：{exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self) -> None:
        ok_body, raw_body_or_error = self._read_request_body()
        if not ok_body:
            self._send_json({"error": str(raw_body_or_error)}, status=HTTPStatus.BAD_REQUEST)
            return
        if self._serve_history_doc_update_api(raw_body_or_error):
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:
        if self._serve_history_doc_delete_api():
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def log_message(self, format_: str, *args) -> None:
        # Keep console output compact.
        print(f"[web] {self.address_string()} - {format_ % args}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="启动法律知识库前端页面。")
    parser.add_argument("--host", default="127.0.0.1", help="绑定主机，默认 127.0.0.1。")
    parser.add_argument("--port", type=int, default=8766, help="监听端口，默认 8766。")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not WEB_DIR.exists():
        print(f"前端目录不存在：{WEB_DIR}")
        return 2

    server = ThreadingHTTPServer((args.host, args.port), AppRequestHandler)
    print(f"Web UI 已启动：http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
