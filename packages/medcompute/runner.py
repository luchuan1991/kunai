"""云端任务编排：开卡 → 注入任务 → 触发 → 轮询 → 回传 → 释放。

为什么要这么绕
--------------
AutoDL 的 API **不支持无卡模式开机**，也**没有「在实例里执行命令」的接口**。
能用的通道只有一条：``start_command`` 在开机时执行一次 + Jupyter 的 contents API 收发文件。

于是采用「**守候脚本**」模式：

1. 创建实例时，``start_command`` 先 ``mkdir`` 任务目录，然后死等一个叫 ``go`` 的文件；
2. 实例 running 后，客户端用 Jupyter HTTP 接口把 ``run.sh`` 和数据传进去；
3. 最后上传一个空的 ``go`` → 守候脚本被唤醒 → 执行 → 写 ``_done``；
4. 客户端轮询到 ``_done`` 就把 ``log.txt`` 和产物拉回来；
5. ``finally`` 里无条件关机、释放，避免忘记关机烧钱。

全链路只用 requests，不引入 paramiko，符合 kunai 零重依赖约定。
"""

from __future__ import annotations

import base64
import time
import uuid as _uuid
from dataclasses import dataclass, field

import requests

from .autodl import AutoDLClient, AutoDLError

#: 任务根目录（AutoDL 网盘，跨实例共享、不随实例释放丢失）
JOB_ROOT = "/root/autodl-nas/kunai/jobs"


@dataclass
class JobResult:
    """任务结果。"""

    ok: bool
    log: str = ""
    files: dict[str, bytes] = field(default_factory=dict)
    elapsed_s: float = 0.0
    cost_yuan: float = 0.0
    job_id: str = ""


class ComputeJob:
    """一次云端任务的完整生命周期。

    Example
    -------
    >>> from medcompute.autodl import AutoDLClient
    >>> from medcompute.runner import ComputeJob
    >>> job = ComputeJob(AutoDLClient(token="xxx"), gpu_spec="4090-48G")
    >>> res = job.run(
    ...     script="python train.py --epochs 50",
    ...     files={"train.py": b"...", "data.csv": b"..."},
    ...     timeout=3600,
    ... )
    >>> print(res.ok, res.cost_yuan)
    """

    #: 卡型无货时的替换顺序（便宜、常用在前，贵的在后）。
    #: 实测 2026-11-29：4080S-32G 有时 300 秒都停在 ``creating``——不是报错，就是不给你机器。
    #: 没有这一层的话，用户看到的是「跑了很久然后超时」，而真实原因是"该卡型暂时没有"。
    FALLBACK_SPECS: tuple[str, ...] = (
        "4090-48G", "3090-48G", "4090D", "5090-32G", "PRO6000-96G", "H800-80G",
    )

    def __init__(
        self,
        client: AutoDLClient,
        gpu_spec: str = "4090-48G",
        image: str = "torch2.0-cu118",
        disk_gb: int = 0,
        data_centers: list[str] | None = None,
        start_timeout: int = 120,
        fallbacks: tuple[str, ...] | list[str] | None = None,
        price_limit: float | None = None,
    ):
        self.client = client
        self.gpu_spec = gpu_spec
        self.start_timeout = start_timeout
        self.price_limit = price_limit
        self.fallbacks = () if price_limit is not None else tuple(fallbacks or self.FALLBACK_SPECS)
        self.gpu_used = gpu_spec      # 实际用上的卡型（可能因无货而变）
        self.image = image
        self.disk_gb = disk_gb
        self.data_centers = data_centers
        self.job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + _uuid.uuid4().hex[:6]
        self._inst: str | None = None
        self._jupyter: str | None = None
        self._token: str | None = None
        # 实例的 Jupyter 域名（*.seetacloud.com:8443）**不能走本机 HTTP 代理**：
        # 实测本地有 HTTP_PROXY 时，requests 会走代理并报
        # `ProxyError: Unable to connect to proxy / Tunnel connection failed`，
        # 表现为"实例起来了但传不上文件"。直连实测可通，所以这里固定 trust_env=False。
        self._s = requests.Session()
        self._s.trust_env = False

    # ---------------------------------------------------------------- 对外主入口

    def run(
        self,
        script: str,
        files: dict[str, bytes] | None = None,
        timeout: int = 3600,
        poll: int = 10,
        keep_alive: bool = False,
    ) -> JobResult:
        """跑一个任务，返回结果。

        Parameters
        ----------
        script
            在实例里执行的 bash 脚本（通常是 ``python train.py ...``）。
        files
            要上传的文件，键为相对任务目录的路径，值为字节。
        timeout
            任务最长运行秒数，到点强制关机（防烧钱）。
        keep_alive
            调试用：保留实例不释放。
        """
        t0 = time.time()
        price = 0.0
        try:
            self._inst = self._create_waiting_instance()
            info = self.client.snapshot(self._inst)
            self._jupyter = self._norm_domain(info["jupyter_domain"])
            self._token = info["jupyter_token"]
            from .provider import check_hourly_rate
            price = float(info.get("price_yuan_per_hour") or 0)
            check_hourly_rate(price, self.price_limit)
            self._wait_jupyter()

            self._upload(script=script, files=files or {})
            self._trigger()
            ok = self._wait_done(timeout=timeout, poll=poll)

            log = self._read_text("log.txt")
            outputs = self._collect_outputs()
            elapsed = time.time() - t0
            return JobResult(
                ok=ok,
                log=log,
                files=outputs,
                elapsed_s=elapsed,
                cost_yuan=round(elapsed / 3600 * price, 2),
                job_id=self.job_id,
            )
        finally:
            if self._inst and not keep_alive:
                self._teardown(self._inst)

    # ---------------------------------------------------------------- 内部步骤

    def _create_waiting_instance(self) -> str:
        """创建实例并等到 running；某档卡型起不来就换下一档。

        「起不来」有两种，都要当无货处理：
        * ``create`` 直接报错（规格不存在 / 配额满）；
        * 一直停在 ``creating``（平台调度不到机器）——这是最常见的一种，
          表现为"等了五分钟什么都没有"，既不是异常也不是成功。
        """
        job_dir = f"{JOB_ROOT}/{self.job_id}"
        start = (
            f"mkdir -p {job_dir} && cd {job_dir} && echo waiting > state.txt && "
            "while [ ! -f go ]; do sleep 3; done && echo running > state.txt && "
            "(bash run.sh > log.txt 2>&1; echo \"exit:$?\" > state.txt; touch _done)"
        )
        tried: list[str] = []
        errors: list[str] = []
        for spec in [self.gpu_spec, *self.fallbacks]:
            if spec in tried:
                continue
            tried.append(spec)
            inst = None
            try:
                inst = self.client.create(
                    gpu_spec=spec, image=self.image, disk_gb=self.disk_gb,
                    data_centers=self.data_centers, name=f"kunai-{self.job_id}",
                    start_command=start)
                self.client.wait_running(inst, timeout=self.start_timeout,
                                         interval=5)
                self.gpu_used = spec
                return inst
            except AutoDLError as exc:
                errors.append(f"{spec}: {exc}")
                if inst:      # 建了但没起来，先回收，别让它继续占额度
                    for act in (self.client.power_off, self.client.release):
                        try:
                            act(inst)
                        except AutoDLError:
                            pass
                        time.sleep(2)
                continue
        raise AutoDLError("没有可用的卡型（都未能启动）：" + " ｜ ".join(errors))

    def _wait_jupyter(self, timeout: int = 240, interval: int = 5) -> None:
        """等 Jupyter 服务真正可响应，再传文件。

        ``status == running`` 只代表容器起来了，JupyterLab 还要几十秒才监听。
        这段时间 ``/api/contents`` 返回的是 HTML 登录页或 503，直接 ``.json()``
        会抛 ``JSONDecodeError: Expecting value: line 1 column 1``——
        完全看不出真实原因（实测踩过一次）。

        所以这里轮询到「200 且 content-type 是 json」为止，并把最后一次的状态
        留在异常信息里，便于区分"还没起来"与"域名/token 不对"。
        """
        t0 = time.time()
        last = "未尝试"
        while time.time() - t0 < timeout:
            try:
                r = self._s.get(
                    f"{self._jupyter}{self.JUPYTER_PREFIX}/?token={self._token}", timeout=15)
                ctype = (r.headers.get("content-type") or "").split(";")[0]
                last = f"HTTP {r.status_code} {ctype}"
                if r.status_code == 200 and "json" in ctype:
                    return
                if r.status_code in (401, 403):
                    raise AutoDLError(f"Jupyter 鉴权失败（{last}）：token 不对或实例未就绪")
            except AutoDLError:
                raise
            except Exception as exc:  # noqa: BLE001 - 网络抖动继续等
                last = f"{type(exc).__name__}: {exc}"
            time.sleep(interval)
        raise AutoDLError(f"Jupyter 未就绪（>{timeout}s，最后状态：{last}）")

    @staticmethod
    def _norm_domain(domain: str) -> str:
        domain = domain.strip()
        if domain.startswith("http"):
            return domain.rstrip("/")
        return f"https://{domain}".rstrip("/")

    # Jupyter contents API -------------------------------------------------

    #: AutoDL 的 Jupyter 前面有反向代理，API 挂在 ``/jupyter/`` 前缀下。
    #:
    #: 实测（2026-11-29）：请求 ``/api/contents/`` 返回 **HTML 首页**（200 + text/html），
    #: 因为整个 ``/api/*`` 被前端 SPA 接管；只有 ``/jupyter/api/contents/`` 才是真 API。
    #: 这不是"没就绪"，`/api/status` 同样返回 HTML——早期把它当成实例没起来，
    #: 白等了好几轮 240 秒。
    JUPYTER_PREFIX = "/jupyter/api/contents"

    def _jurl(self, path: str) -> str:
        return f"{self._jupyter}{self.JUPYTER_PREFIX}/{path.lstrip('/')}?token={self._token}"

    def _ensure_dir(self, job_rel: str) -> None:
        """逐级创建目录（Jupyter 不会自动建父目录）。"""
        parts = job_rel.strip("/").split("/")
        for i in range(1, len(parts) + 1):
            sub = "/".join(parts[:i])
            self._s.put(
                self._jurl(sub),
                json={"type": "directory"},
                timeout=30,
            )  # 已存在会返回 409，忽略

    def _put_file(self, rel: str, data: bytes) -> None:
        """上传单文件到任务目录（二进制走 base64）。

        文本统一成 LF：Windows 上生成的脚本是 CRLF，bash 会把 ``job.py\r``
        当成文件名（`can't open file 'job.py\n'`），看着像脚本没生成，实则是行尾。
        """
        if rel.endswith((".sh", ".py", ".txt", ".csv", ".tsv", ".json", ".jsonl", ".yaml")):
            data = data.replace(b"\r\n", b"\n")
        self._ensure_dir(f"{JOB_ROOT.strip('/')}/{self.job_id}")
        path = f"{JOB_ROOT.strip('/')}/{self.job_id}/{rel}"
        try:
            text = data.decode("utf-8")
            body = {"type": "file", "format": "text", "content": text}
        except UnicodeDecodeError:
            body = {
                "type": "file",
                "format": "base64",
                "content": base64.b64encode(data).decode(),
            }
        r = self._s.put(self._jurl(path), json=body, timeout=120)
        if r.status_code not in (200, 201):
            raise AutoDLError(f"上传 {rel} 失败：HTTP {r.status_code}")

    def _get_file(self, rel: str) -> bytes | None:
        r = self._s.get(
            self._jurl(f"{JOB_ROOT.strip('/')}/{self.job_id}/{rel}"), timeout=60
        )
        if r.status_code == 404:
            return None
        r.raise_for_status()
        ctype = (r.headers.get("content-type") or "").split(";")[0]
        if "json" not in ctype:
            # 返回 HTML 基本就是「还没就绪」或「被代理/网关拦了」，
            # 直接 json() 会把这两种情况都变成 JSONDecodeError。
            raise AutoDLError(
                f"读取 {rel} 时 Jupyter 返回非 JSON（HTTP {r.status_code} {ctype}）："
                "实例可能仍在初始化")
        info = r.json()
        if info.get("format") == "base64":
            return base64.b64decode(info["content"])
        return info.get("content", "").encode()

    def _read_text(self, rel: str) -> str:
        raw = self._get_file(rel)
        return raw.decode("utf-8", errors="replace") if raw else ""

    # 任务注入 -------------------------------------------------------------

    def _upload(self, script: str, files: dict[str, bytes]) -> None:
        self._put_file("run.sh", script.encode())
        for name, data in files.items():
            self._put_file(name, data)

    def _trigger(self) -> None:
        """上传 go 文件，唤醒守候脚本。"""
        self._put_file("go", b"1")

    def _wait_done(self, timeout: int, poll: int) -> bool:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self._get_file("_done") is not None:
                return True
            time.sleep(poll)
        return False

    def _collect_outputs(self) -> dict[str, bytes]:
        """收集任务目录里除控制文件外的产物。

        只拉回 ``outputs/`` 下的文件——大文件（模型权重）建议写到这里后
        再单独走网盘下载，避免 HTTP 拉取超时。
        """
        out: dict[str, bytes] = {}
        r = self._s.get(
            self._jurl(f"{JOB_ROOT.strip('/')}/{self.job_id}/outputs"), timeout=30
        )
        if r.status_code != 200:
            return out
        for item in r.json().get("content", []):
            if item.get("type") != "file":
                continue
            raw = self._get_file(f"outputs/{item['name']}")
            if raw is not None:
                out[item["name"]] = raw
        return out

    # 回收 -----------------------------------------------------------------

    def _teardown(self, inst: str) -> None:
        """无条件关机 + 释放。任何一步失败都不该拦住后面一步。"""
        for action in (self.client.power_off, self.client.release):
            try:
                action(inst)
            except Exception:  # noqa: BLE001 - 回收失败不应掩盖主流程异常
                time.sleep(2)
