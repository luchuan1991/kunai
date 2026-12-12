"""GB 级数据通道自测：SigV4 签名、分片上传、断点续传、打包命令。

跑法::

    cd packages && python medcompute/test_storage.py

用本地假 S3 服务验证流程。**签名算法的正确性无法靠假服务证明**——这里验证的是
「构造对、流程对、幂等对、命令对」，最终的签名正确性必须用真实凭证跑一次
``python -m medcompute storage --verify``。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from medcompute import storage as st  # noqa: E402
from medcompute.provider import ComputeError, ComputeProvider  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"✓ {name}" + (f"（{detail}）" if detail else ""))
    else:
        FAILED.append(name)
        print(f"✗ {name} {detail}")


# ---------------------------------------------------------------------------
# 假 S3
# ---------------------------------------------------------------------------
class FakeS3:
    objects: dict[str, bytes] = {}
    meta: dict[str, str] = {}
    uploads: dict[str, dict[int, bytes]] = {}
    calls: list[tuple[str, str, str]] = []
    head_miss_once: set[str] = set()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_a):  # 静音
        return

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))

    def _record(self, method: str, parsed) -> None:
        FakeS3.calls.append((method, parsed.path, parsed.query))

    def _ok(self, body: bytes = b"", etag: str = "") -> None:
        self.send_response(200)
        if etag:
            self.send_header("ETag", f'"{etag}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _not_found(self) -> None:
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        parsed = urlparse(self.path)
        self._record("HEAD", parsed)
        if parsed.path in FakeS3.objects:
            self.send_response(200)
            self.send_header("x-amz-meta-sha256", FakeS3.meta.get(parsed.path, ""))
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self._not_found()

    def do_PUT(self):
        parsed = urlparse(self.path)
        q = parse_qs(parsed.query, keep_blank_values=True)
        body = self._body()
        self._record("PUT", parsed)
        if "uploadId" in q:
            uid = q["uploadId"][0]
            FakeS3.uploads.setdefault(uid, {})[int(q["partNumber"][0])] = body
        else:
            FakeS3.objects[parsed.path] = body
            FakeS3.meta[parsed.path] = self.headers.get("x-amz-meta-sha256", "")
        self._ok(etag="e" + hashlib.md5(body).hexdigest()[:8])

    def do_POST(self):
        parsed = urlparse(self.path)
        q = parse_qs(parsed.query, keep_blank_values=True)
        self._body()
        self._record("POST", parsed)
        if "uploads" in q:
            uid = f"up-{len(FakeS3.uploads) + 1}"
            FakeS3.uploads[uid] = {}
            self._ok(f"<InitiateMultipartUploadResult><UploadId>{uid}"
                     f"</UploadId></InitiateMultipartUploadResult>".encode())
        elif "uploadId" in q:
            uid = q["uploadId"][0]
            parts = FakeS3.uploads.pop(uid, {})
            FakeS3.objects[parsed.path] = b"".join(parts[k] for k in sorted(parts))
            self._ok(b"<CompleteMultipartUploadResult/>")
        else:
            self._not_found()

    def do_GET(self):
        parsed = urlparse(self.path)
        self._record("GET", parsed)
        blob = FakeS3.objects.get(parsed.path)
        if blob is None:
            self._not_found()
        else:
            self._ok(blob)


def start_fake() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


# ---------------------------------------------------------------------------
# 用例
# ---------------------------------------------------------------------------
def test_encode() -> None:
    check("空格编码", st._uri_encode("a b") == "a%20b", st._uri_encode("a b"))
    check("斜杠保留", st._uri_encode("a/b", keep_slash=True) == "a/b")
    check("斜杠编码", st._uri_encode("a/b") == "a%2Fb")
    check("中文按 UTF-8", st._uri_encode("片") == "%E7%89%87", st._uri_encode("片"))
    check("波浪号不编码", st._uri_encode("~a") == "~a")


def test_signature_shape(base: str) -> None:
    cfg = st.S3Config(endpoint=base, bucket="kb", access_key="AKIDEXAMPLE",
                      secret_key="wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
                      region="us-east-1", prefix="kunai", addressing="path")
    ch = st.S3Channel(cfg)

    h1 = ch._sign("PUT", "kunai/a.csv", payload_hash="abc", now=1700000000)
    h2 = ch._sign("PUT", "kunai/a.csv", payload_hash="abc", now=1700000000)
    check("签名稳定", h1["Authorization"] == h2["Authorization"])

    h3 = ch._sign("PUT", "kunai/b.csv", payload_hash="abc", now=1700000000)
    check("换路径签名变", h1["Authorization"] != h3["Authorization"])

    h4 = ch._sign("PUT", "kunai/a.csv", payload_hash="abd", now=1700000000)
    check("换内容签名变", h1["Authorization"] != h4["Authorization"])

    h5 = ch._sign("PUT", "kunai/a.csv", payload_hash="abc", now=1700086400)
    check("换时间签名变", h1["Authorization"] != h5["Authorization"])

    auth = h1["Authorization"]
    check("算法标识正确", auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/"))
    check("scope 含 region 与 service", "/us-east-1/s3/aws4_request" in auth)
    check("签了 host 与 content-sha256",
          "host;x-amz-content-sha256;x-amz-date" in auth, auth.split("SignedHeaders=")[1][:48])
    check("存在 payload 哈希头", "x-amz-content-sha256" in h1)

    # 路径风格：bucket 进路径
    check("path 寻址把 bucket 放路径", ch._url("kunai/a.csv").endswith("/kb/kunai/a.csv"),
          ch._url("kunai/a.csv"))

    cfg2 = st.S3Config(endpoint=base, bucket="kb", access_key="AK", secret_key="SK",
                       region="cn-wlcb", addressing="virtual")
    ch2 = st.S3Channel(cfg2)
    check("virtual 寻址把 bucket 放子域", ch2._host().startswith("kb."), ch2._host())

    url = ch.presign_get("kunai/a.csv", ttl=600, now=1700000000)
    check("预签名含算法与寿命", "X-Amz-Algorithm=AWS4-HMAC-SHA256" in url
          and "X-Amz-Expires=600" in url)
    check("预签名含签名值", "X-Amz-Signature=" in url)
    check("预签名参数按字典序", url.index("X-Amz-Algorithm") < url.index("X-Amz-Signature"))


def test_channels(tmp: Path, base: str) -> None:
    small = tmp / "params.json"
    small.write_text('{"a": 1}', encoding="utf-8")
    staged = st.InlineChannel().stage({"params.json": small})
    check("内联通道", staged[0].mode == "inline" and staged[0].size == 8)

    big = tmp / "big.bin"
    big.write_bytes(b"x" * (st.INLINE_LIMIT + 1))
    try:
        st.InlineChannel().stage({"big.bin": big})
        ok = False
    except st.StorageError:
        ok = True
    check("内联超限报错", ok)

    shared = st.SharedPathChannel(root="/mnt/nas").stage({"inputs/slide.svs": big})
    check("共享盘通道给路径", shared[0].mode == "shared"
          and shared[0].ref == "/mnt/nas/inputs/slide.svs", shared[0].ref)

    check("小文件选内联", isinstance(st.pick_channel(1000), st.InlineChannel))
    cfg = st.S3Config(endpoint=base, bucket="kb", access_key="A", secret_key="S",
                      addressing="path")
    check("大文件选 s3", isinstance(st.pick_channel(10_000_000, cfg), st.S3Channel))
    check("强制远端不用内联", isinstance(
        st.pick_channel(1000, cfg, allow_inline=False), st.S3Channel))

    try:
        st.pick_channel(10_000_000)
        ok = False
    except st.StorageError as exc:
        ok = "对象存储" in str(exc)
    check("无配置时给出可执行的提示", ok)


def test_upload(tmp: Path, base: str) -> None:
    cfg = st.S3Config(endpoint=base, bucket="kb", access_key="A", secret_key="S",
                      region="us-east-1", prefix="kunai", addressing="path")
    ch = st.S3Channel(cfg, part_size=1024)

    f = tmp / "small.csv"
    f.write_bytes(b"a,b\n1,2\n")
    staged = ch.upload(f)
    check("小文件单次 PUT", staged.mode == "url" and staged.size == 8)
    check("对象已落到假 S3", "/kb/kunai/" in list(FakeS3.objects)[-1],
          list(FakeS3.objects)[-1])

    before = len(FakeS3.calls)
    again = ch.upload(f)
    puts = [c for c in FakeS3.calls[before:] if c[0] == "PUT"]
    check("同内容重复上传被跳过", not puts and again.sha256 == staged.sha256)

    big = tmp / "big.bin"
    big.write_bytes(os.urandom(3500))
    counts = len(FakeS3.objects)
    staged2 = ch.upload(big, key="kunai/big.bin")
    puts = [c for c in FakeS3.calls if c[0] == "PUT" and "uploadId" in c[2]]
    check("分片上传用了 4 片", len(puts) >= 4, f"{len(puts)} 片")
    check("合并后对象存在", "/kb/kunai/big.bin" in FakeS3.objects)
    check("内容未损坏",
          hashlib.sha256(FakeS3.objects["/kb/kunai/big.bin"]).hexdigest() == staged2.sha256)
    check("新对象写入", len(FakeS3.objects) > counts)

    # 断点续传：预置已完成分片，只该传剩下的
    big2 = tmp / "big2.bin"
    big2.write_bytes(os.urandom(3000))
    digest = st._sha256_file(big2)
    state = tmp / "state"
    state.mkdir(exist_ok=True)
    full = ch._part_ranges(3000)
    FakeS3.uploads["up-resume"] = {}
    (state / f".upload-{digest[:16]}.json").write_text(json.dumps({
        "upload_id": "up-resume",
        "parts": [{"PartNumber": 1, "ETag": "e1"}, {"PartNumber": 2, "ETag": "e2"}],
    }), encoding="utf-8")
    before = len(FakeS3.calls)
    ch.upload(big2, key="kunai/big2.bin", state_dir=state)
    part_puts = [c for c in FakeS3.calls[before:] if c[0] == "PUT" and "uploadId" in c[2]]
    check("续传只补剩余分片", len(part_puts) == len(full) - 2,
          f"共 {len(full)} 片，续传 {len(part_puts)} 片")
    check("续传后 state 清理", not list(state.glob(".upload-*.json")))


def test_pack(tmp: Path) -> None:
    script = "python train.py"
    packed = ComputeProvider.pack_task(
        script, {}, staged=[
            st.StagedFile(name="inputs/slide.svs", mode="url",
                          ref="https://x/y?sign=1", size=10, sha256="ab"),
            st.StagedFile(name="inputs/notes.csv", mode="shared", ref="/mnt/nas/notes.csv"),
            st.StagedFile(name="p.json", mode="inline", ref="eyJhIjoxfQ=="),
        ])
    check("url 用 curl 拉", 'curl -fsSL' in packed and 'https://x/y?sign=1' in packed)
    check("url 有 wget 兜底", "wget -q -O" in packed)
    check("shared 用软链", 'ln -sf "/mnt/nas/notes.csv"' in packed)
    check("inline 解码", 'base64 -d > "p.json"' in packed)
    check("建父目录", "mkdir -p inputs" in packed)
    check("脚本在最后执行", packed.strip().endswith(script))

    try:
        ComputeProvider.pack_task(script, {"a.bin": b"x" * 200_000})
        ok = False
    except ComputeError as exc:
        ok = exc.kind.value == "channel"
    check("内联超限仍报错", ok)

    try:
        ComputeProvider.pack_task(script, {}, staged=[
            st.StagedFile(name="a", mode="weird", ref="?")])
        ok = False
    except ComputeError:
        ok = True
    check("未知取数方式报错", ok)


def test_stage_guard(tmp: Path) -> None:
    """没有对象存储配置时，_stage 必须给出可执行提示而不是空指针。"""
    from medcompute.execute import TaskRunner

    runner = TaskRunner.__new__(TaskRunner)   # 不初始化硬件探测
    for key in ("KUNAI_S3_ENDPOINT", "KUNAI_S3_BUCKET", "KUNAI_S3_ACCESS_KEY",
                "KUNAI_S3_SECRET_KEY", "KUNAI_SHARED_ROOT"):
        os.environ.pop(key, None)

    big = tmp / "x.bin"
    big.write_bytes(b"0" * 1000)
    try:
        runner._stage({"x.bin": big}, "job1")
        ok = False
    except st.StorageError as exc:
        ok = "对象存储" in str(exc)
    check("未配置存储时提示清楚", ok)

    os.environ["KUNAI_SHARED_ROOT"] = str(tmp)
    staged = runner._stage({"x.bin": big}, "job1")
    check("配置共享盘后可用", staged and staged[0].mode == "shared")
    os.environ.pop("KUNAI_SHARED_ROOT", None)


def main() -> int:
    server, base = start_fake()
    tmp = Path(tempfile.mkdtemp(prefix="kunai-storage-"))
    try:
        test_encode()
        test_signature_shape(base)
        test_channels(tmp, base)
        test_upload(tmp, base)
        test_pack(tmp)
        test_stage_guard(tmp)
    finally:
        server.shutdown()

    print(f"\n{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
