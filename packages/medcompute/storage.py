"""GB 级数据通道：把本地大数据送到云端实例。

为什么不能继续内联
------------------
`:meth:`medcompute.provider.ComputeProvider.pack_task` 把文件 base64 进命令，
而 CompShare 的 exec 命令上限是 256 KiB。一个 300 MB 的病理切片 base64 后是
400 MB，差三个数量级。所以大文件必须走外部队列，命令里只留「去哪拿」。

三条通向云端的路，按场景选
--------------------------
=============  ========================  ==================  ==============
通道            传输                      实例内怎么读          适用
=============  ========================  ==================  ==============
``inline``     base64 进命令             已落盘              < 150 KB 的脚本/参数
``shared``     不传（本来就在共享盘）    直接读挂载路径       医院 NAS、同区文件系统
``s3``         分片上传到对象存储        预签名 URL + curl    GB 级切片、组学矩阵
=============  ========================  ==================  ==============

为什么是「上传走 SigV4、下载走预签名 URL」
-----------------------------------------
实例里不一定装了 rclone 或 AWS CLI，也不该把 AK/SK 塞进云主机。预签名 GET URL
自带授权、有寿命，实例内一条 ``curl -L -o`` 就能取，不需要任何额外工具或凭证。

US3、OSS、COS、MinIO 都是 S3 兼容协议，这一套实现覆盖四家。region 与 endpoint
按各家规则填，不写死。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import requests

#: 单个 PUT 的硬上限。超过就走分片，S3 协议规定单对象最大 5 TB
SINGLE_PUT_LIMIT = 5 * 1024 ** 3
#: 分片大小。8 MB 是 S3 兼容实现的通用最小值附近，太小会产生海量请求
PART_SIZE = 16 * 1024 ** 2
#: 内联阈值。base64 会膨胀 4/3，还要留出脚本本身的空间
INLINE_LIMIT = 150_000
#: 预签名 URL 寿命。够实例开机（65-90 秒）+ 下载几百 MB
PRESIGN_TTL = 6 * 3600


class StorageError(RuntimeError):
    """存储通道失败。message 面向用户，不含 AK/SK。"""


@dataclass
class StagedFile:
    """一个已经「放到云端能拿到的地方」的文件。"""

    name: str        # 任务内的相对路径，如 inputs/slide.svs
    mode: str        # inline | shared | url
    ref: str         # base64 内容 / 绝对路径 / 预签名 URL
    size: int = 0
    sha256: str = ""

    def public_view(self) -> dict[str, object]:
        """给日志与前端看的视图，**不带 ref**（里面可能有签名）。"""
        return {"name": self.name, "mode": self.mode, "size": self.size,
                "sha256": self.sha256[:12]}


class DataChannel(Protocol):
    """数据通道的能力声明。编排层只看这两个属性决定走哪条路。"""

    name: str
    #: 单文件上限，0 表示不限
    max_bytes: int

    def stage(self, files: dict[str, Path], prefix: str = "") -> list[StagedFile]:
        ...


# ---------------------------------------------------------------------------
# inline：小文件
# ---------------------------------------------------------------------------
@dataclass
class InlineChannel:
    name: str = "inline"
    max_bytes: int = INLINE_LIMIT

    def stage(self, files: dict[str, Path], prefix: str = "") -> list[StagedFile]:
        out: list[StagedFile] = []
        total = 0
        for name, path in files.items():
            data = path.read_bytes()
            total += len(data)
            if total > self.max_bytes:
                raise StorageError(
                    f"内联合计超过 {self.max_bytes // 1000} KB。"
                    "大文件请改用 s3 通道或共享盘"
                )
            out.append(StagedFile(name=name, mode="inline",
                                  ref=base64.b64encode(data).decode(),
                                  size=len(data), sha256=_sha256_file(path)))
        return out


# ---------------------------------------------------------------------------
# shared：共享盘，零传输
# ---------------------------------------------------------------------------
@dataclass
class SharedPathChannel:
    """医院 NAS 或与实例共享的挂载点。

    只在「实例能挂到同一份存储」时有意义。公网云实例挂不到医院内网 NAS，
    所以这个通道主要用于同区文件系统（如 CFS）和本地调试。
    """

    root: str
    name: str = "shared"
    max_bytes: int = 0

    def stage(self, files: dict[str, Path], prefix: str = "") -> list[StagedFile]:
        out = []
        for name, path in files.items():
            target = Path(self.root) / name
            out.append(StagedFile(
                name=name, mode="shared", ref=target.as_posix(),
                size=path.stat().st_size if path.exists() else 0,
                sha256=_sha256_file(path) if path.exists() else "",
            ))
        return out


# ---------------------------------------------------------------------------
# s3：SigV4 + 分片 + 预签名下载
# ---------------------------------------------------------------------------
def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def _uri_encode(text: str, keep_slash: bool = False) -> str:
    """SigV4 要求的编码：只有 ``A-Za-z0-9-._~`` 与（可选的）``/`` 不编码。

    ``quote`` 默认不编码 ``/``，要显式 safe="" 才对；这一步写错会导致签名
    与服务器算的不一致，是最常见的第一号坑。
    """
    safe = "/-._~" if keep_slash else "-._~"
    return quote(text, safe=safe)


@dataclass
class S3Config:
    """一家 S3 兼容存储的接入参数。US3 / OSS / COS / MinIO 都用这一份。"""

    endpoint: str            # https://s3-cn-wlcb.ufileos.com
    bucket: str
    access_key: str
    secret_key: str
    region: str = "cn-wlcb"
    prefix: str = "kunai"    # 对象键前缀，便于按客户隔离与生命周期清理
    #: ``virtual`` = bucket.endpoint/key（US3/OSS/COS 默认）
    #: ``path``    = endpoint/bucket/key（MinIO 默认，自建常用）
    addressing: str = "virtual"

    @classmethod
    def from_env(cls) -> S3Config | None:
        ak = os.getenv("KUNAI_S3_ACCESS_KEY", "")
        sk = os.getenv("KUNAI_S3_SECRET_KEY", "")
        bucket = os.getenv("KUNAI_S3_BUCKET", "")
        endpoint = os.getenv("KUNAI_S3_ENDPOINT", "")
        if not (ak and sk and bucket and endpoint):
            return None
        return cls(endpoint=endpoint, bucket=bucket, access_key=ak, secret_key=sk,
                   region=os.getenv("KUNAI_S3_REGION", "cn-wlcb"),
                   prefix=os.getenv("KUNAI_S3_PREFIX", "kunai"),
                   addressing=os.getenv("KUNAI_S3_ADDRESSING", "virtual"))

    def validate(self) -> None:
        missing = [k for k, v in (("endpoint", self.endpoint), ("bucket", self.bucket),
                                  ("access_key", self.access_key),
                                  ("secret_key", self.secret_key)) if not v]
        if missing:
            raise StorageError(f"对象存储配置缺少：{', '.join(missing)}")


class S3Channel:
    """S3 兼容对象存储通道。

    - 上传：分片（CreateMultipartUpload / UploadPart / Complete），断点可续
    - 下载：预签名 URL，实例内 curl 即可，不需要凭证
    - 去重：对象上记 ``x-amz-meta-sha256``，同内容重复上传直接跳过
    """

    name = "s3"
    max_bytes = SINGLE_PUT_LIMIT

    def __init__(self, config: S3Config, part_size: int = PART_SIZE,
                 timeout: int = 120, session: requests.Session | None = None) -> None:
        config.validate()
        self.cfg = config
        self.part_size = part_size
        self.timeout = timeout
        self._s = session or requests.Session()

    # ------------------------------------------------------------------ 签名
    def _canonical_query(self, params: dict[str, str]) -> str:
        items = sorted((_uri_encode(k), _uri_encode(v)) for k, v in params.items())
        return "&".join(f"{k}={v}" for k, v in items)

    def _sign(self, method: str, key: str, params: dict[str, str] | None = None,
              payload_hash: str = "UNSIGNED-PAYLOAD",
              extra_headers: dict[str, str] | None = None,
              now: float | None = None) -> dict[str, str]:
        """返回可直接用于 requests 的请求头。"""
        params = params or {}
        now = now or time.time()
        amz_date = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
        date_stamp = amz_date[:8]

        headers = {
            "host": self._host(),
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        for k, v in (extra_headers or {}).items():
            headers[k.lower()] = v.strip()

        canonical_uri = self._path(key)
        canonical_headers = "".join(f"{k}:{v}\n" for k, v in sorted(headers.items()))
        signed = ";".join(sorted(headers))

        canonical_request = "\n".join([
            method,
            canonical_uri,
            self._canonical_query(params),
            canonical_headers,
            signed,
            payload_hash,
        ])
        scope = f"{date_stamp}/{self.cfg.region}/s3/aws4_request"
        string_to_sign = "\n".join([
            "AWS4-HMAC-SHA256", amz_date, scope, _sha256_bytes(canonical_request.encode()),
        ])
        k = _hmac(("AWS4" + self.cfg.secret_key).encode(), date_stamp)
        k = _hmac(k, self.cfg.region)
        k = _hmac(k, "s3")
        k = _hmac(k, "aws4_request")
        signature = hmac.new(k, string_to_sign.encode(), hashlib.sha256).hexdigest()

        headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.cfg.access_key}/{scope}, "
            f"SignedHeaders={signed}, Signature={signature}"
        )
        headers.pop("host", None)   # requests 自己带
        return headers

    def _host(self) -> str:
        """请求的 Host 头。virtual 风格把 bucket 放在子域，path 风格放在路径里。"""
        base = self.cfg.endpoint.replace("https://", "").replace("http://", "").rstrip("/")
        if self.cfg.addressing == "path":
            return base
        return f"{self.cfg.bucket}.{base}"

    def _scheme(self) -> str:
        return "http" if self.cfg.endpoint.startswith("http://") else "https"

    def _path(self, key: str) -> str:
        """URL 路径，同时就是 SigV4 的 canonical URI。"""
        encoded = "/" + _uri_encode(key, keep_slash=True) if key else "/"
        if self.cfg.addressing == "path":
            return f"/{self.cfg.bucket}{encoded}"
        return encoded

    def _url(self, key: str) -> str:
        return f"{self._scheme()}://{self._host()}{self._path(key)}"

    def _object_key(self, name: str) -> str:
        prefix = self.cfg.prefix.strip("/")
        return f"{prefix}/{name}" if prefix else name

    # ------------------------------------------------------------------ 预签名
    def presign_get(self, key: str, ttl: int = PRESIGN_TTL,
                    now: float | None = None) -> str:
        """生成 GET 预签名 URL。实例内 ``curl -L -o`` 即可下载，无需任何凭证。"""
        now = now or time.time()
        amz_date = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
        date_stamp = amz_date[:8]
        scope = f"{date_stamp}/{self.cfg.region}/s3/aws4_request"
        params = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.cfg.access_key}/{scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(int(ttl)),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_uri = self._path(key)
        canonical_query = self._canonical_query(params)
        canonical_request = "\n".join([
            "GET", canonical_uri, canonical_query,
            f"host:{self._host()}\n", "host", "UNSIGNED-PAYLOAD",
        ])
        string_to_sign = "\n".join([
            "AWS4-HMAC-SHA256", amz_date, scope, _sha256_bytes(canonical_request.encode()),
        ])
        k = _hmac(("AWS4" + self.cfg.secret_key).encode(), date_stamp)
        k = _hmac(k, self.cfg.region)
        k = _hmac(k, "s3")
        k = _hmac(k, "aws4_request")
        sig = hmac.new(k, string_to_sign.encode(), hashlib.sha256).hexdigest()
        return f"{self._url(key)}?{canonical_query}&X-Amz-Signature={sig}"

    # ------------------------------------------------------------------ 上传
    def exists(self, key: str, sha256: str) -> bool:
        """对象已在且内容一致则跳过上传。断点续传与重复任务都靠它省钱。"""
        url = self._url(key)
        try:
            resp = self._s.head(url, headers=self._sign("HEAD", key),
                                timeout=self.timeout)
        except requests.RequestException:
            return False
        if resp.status_code != 200:
            return False
        return resp.headers.get("x-amz-meta-sha256", "") == sha256

    def upload(self, path: Path, key: str | None = None,
               state_dir: Path | None = None) -> StagedFile:
        """上传一个文件。大于一个分片就走 multipart，中断可续。

        ``state_dir`` 存 uploadId 与已完成分片；进程被杀后重跑会接着传，
        不用从 0 开始——GB 级文件断一次重传几十分钟，医生不会忍。
        """
        path = Path(path)
        if not path.is_file():
            raise StorageError(f"文件不存在：{path.name}")
        size = path.stat().st_size
        digest = _sha256_file(path)
        key = key or self._object_key(f"{digest[:16]}_{path.name}")

        if self.exists(key, digest):
            return StagedFile(name=path.name, mode="url",
                              ref=self.presign_get(key), size=size, sha256=digest)

        if size <= self.part_size:
            self._put_single(path, key, digest)
        else:
            self._put_multipart(path, key, digest, state_dir)
        return StagedFile(name=path.name, mode="url",
                          ref=self.presign_get(key), size=size, sha256=digest)

    def _put_single(self, path: Path, key: str, digest: str) -> None:
        data = path.read_bytes()
        headers = self._sign("PUT", key, payload_hash=_sha256_bytes(data),
                             extra_headers={"x-amz-meta-sha256": digest,
                                            "content-type": "application/octet-stream"})
        resp = self._s.put(self._url(key), data=data, headers=headers,
                           timeout=self.timeout)
        self._raise(resp, "上传")

    def _part_ranges(self, size: int) -> list[tuple[int, int]]:
        out = []
        for i in range(0, size, self.part_size):
            out.append((i, min(i + self.part_size, size)))
        return out

    def _put_multipart(self, path: Path, key: str, digest: str,
                       state_dir: Path | None) -> None:
        state_file = None
        if state_dir is not None:
            state_dir.mkdir(parents=True, exist_ok=True)
            state_file = state_dir / f".upload-{digest[:16]}.json"

        state = {"upload_id": "", "parts": []}
        if state_file and state_file.exists():
            try:
                state = json.loads(state_file.read_text(encoding="utf-8"))
            except ValueError:
                state = {"upload_id": "", "parts": []}

        if not state.get("upload_id"):
            params = {"uploads": ""}
            headers = self._sign("POST", key, params=params,
                                 extra_headers={"x-amz-meta-sha256": digest})
            resp = self._s.post(self._url(key), params=params, headers=headers,
                                timeout=self.timeout)
            self._raise(resp, "创建分片上传")
            body = resp.text
            start = body.find("<UploadId>")
            end = body.find("</UploadId>")
            if start < 0 or end < 0:
                raise StorageError("创建分片上传后没有拿到 UploadId")
            state["upload_id"] = body[start + 10:end]
            state["parts"] = []
            self._save_state(state_file, state)

        upload_id = state["upload_id"]
        done = {int(p["PartNumber"]): p for p in state.get("parts", [])}
        ranges = self._part_ranges(path.stat().st_size)

        with path.open("rb") as fh:
            for idx, (start, end) in enumerate(ranges, start=1):
                if idx in done:
                    continue
                fh.seek(start)
                chunk = fh.read(end - start)
                params = {"partNumber": str(idx), "uploadId": upload_id}
                headers = self._sign("PUT", key, params=params,
                                     payload_hash=_sha256_bytes(chunk))
                resp = self._s.put(self._url(key), params=params, data=chunk,
                                   headers=headers, timeout=self.timeout)
                self._raise(resp, f"上传第 {idx} 片")
                etag = resp.headers.get("ETag", "").strip('"')
                state["parts"].append({"PartNumber": idx, "ETag": etag})
                self._save_state(state_file, state)

        body = "<CompleteMultipartUpload>" + "".join(
            f"<Part><PartNumber>{p['PartNumber']}</PartNumber>"
            f"<ETag>\"{p['ETag']}\"</ETag></Part>"
            for p in sorted(state["parts"], key=lambda x: int(x["PartNumber"]))
        ) + "</CompleteMultipartUpload>"
        raw = body.encode()
        params = {"uploadId": upload_id}
        headers = self._sign("POST", key, params=params, payload_hash=_sha256_bytes(raw),
                             extra_headers={"content-type": "application/xml"})
        resp = self._s.post(self._url(key), params=params, data=raw,
                            headers=headers, timeout=self.timeout)
        self._raise(resp, "合并分片")
        if state_file and state_file.exists():
            state_file.unlink(missing_ok=True)

    @staticmethod
    def _save_state(state_file: Path | None, state: dict) -> None:
        if state_file is not None:
            state_file.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _raise(resp: requests.Response, action: str) -> None:
        if resp.status_code < 300:
            return
        # 只回前 300 字：S3 的错误体里可能带请求 id，够定位就行
        detail = (resp.text or "").strip()[:300].replace("\n", " ")
        raise StorageError(f"{action}失败 HTTP {resp.status_code}：{detail}")

    # ------------------------------------------------------------------ 通道接口
    def stage(self, files: dict[str, Path], prefix: str = "") -> list[StagedFile]:
        out = []
        for name, path in files.items():
            out.append(self.upload(Path(path), key=self._object_key(
                f"{prefix}{name}" if prefix else name)))
        return out


# ---------------------------------------------------------------------------
# 选择通道
# ---------------------------------------------------------------------------
def pick_channel(total_bytes: int, config: S3Config | None = None,
                 shared_root: str = "", allow_inline: bool = True) -> DataChannel:
    """按数据量自动选通道。GB 级走对象存储，小文件内联。

    ``allow_inline=False`` 用于「调用方已明确这是大文件」的场景：即便某个文件
    刚好小于阈值，也不该塞进命令参数，走对象存储更稳。
    """
    if allow_inline and total_bytes <= INLINE_LIMIT:
        return InlineChannel()
    if config is not None:
        return S3Channel(config)
    if shared_root:
        return SharedPathChannel(root=shared_root)
    raise StorageError(
        f"数据 {total_bytes / 1e6:.1f} MB 超过内联上限，但没有可用的对象存储。"
        "请设置 KUNAI_S3_ENDPOINT / KUNAI_S3_BUCKET / KUNAI_S3_ACCESS_KEY / "
        "KUNAI_S3_SECRET_KEY，或配置共享盘路径"
    )


def is_large_path(path: Path) -> bool:
    return Path(path).stat().st_size > INLINE_LIMIT
