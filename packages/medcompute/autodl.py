"""AutoDL 算力代理客户端（官方 OpenAPI 最小封装）。

对应文档：https://www.autodl.com/docs/instance_pro_api/
鉴权：控制台 → 账号 → 设置 → 开发者 Token，直接放 ``Authorization`` 头（**无 Bearer 前缀**）。
      需要个人实名或企业认证后才能调用。

本文件只管「把接口调通」，不做任务编排——编排见 ``runner.py``。

几个必须知道的坑（都在代码里处理了）：
1. 金额单位是 0.001 元，接口返回 ``1970`` 实际是 1.97 元/时，本文件统一除 1000。
2. ``power_off`` 之后才能 ``release``，顺序错了会释放失败。
3. API **不支持无卡模式开机**，所以「先无卡传数据省 95% 费用」只能走网盘 + Web 控制台，
   不能走 API。代码里用 ``start_command`` 里 ``sleep`` 保活 + Jupyter 通道传文件来绕过。
4. 公共镜像 UUID 与 GPU 规格 ID 会随平台更新，见文末 ``GPU_SPECS`` / ``IMAGES``，过期请以官网附录为准。
"""

from __future__ import annotations

from typing import Any

import requests

from .provider import REGISTRY, ComputeError, ComputeProvider, ErrorKind, check_hourly_rate

DEFAULT_BASE = "https://api.autodl.com"

#: 前台展示名 → API 算力规格 ID。
#:
#: 右边这 7 个 ID 来自官方附录（https://www.autodl.com/docs/instance_pro_api/ 文末
#: 「GPU型号和算力规格ID对应表」），是平台**全部**可创建规格。左边多出来的几行是
#: 路由层（``router.GPU_CATALOG``）使用的统一卡名——它比平台目录粗，
#: 例如把 12G 的 3080Ti 也列为一档。
#:
#: 映射原则：**向上就近**。3080Ti(12G) 与 3090(24G) 都落到 32G 的 v-32g-p，
#: A800(80G) 落到 H800。降级会 OOM，升级只会多花一点钱。
GPU_SPECS: dict[str, str] = {
    # 平台原生规格
    "4090-48G": "v-48g",
    "3090-48G": "v-48g-350w",
    "4090D": "4090D",
    "5090-32G": "5090-p",
    "PRO6000-96G": "pro6000-p",
    "4080S-32G": "v-32g-p",
    "H800-80G": "h800",
    # 路由层统一卡名 → 平台规格（向上就近）
    "3080Ti": "v-32g-p",
    "3090": "v-32g-p",
    "4090": "v-48g",
    "A800": "h800",
    "H800": "h800",
}

#: 公共基础镜像（PyTorch 系），键名自取，值为官方 image_uuid
IMAGES: dict[str, str] = {
    "torch2.0-cu118": "base-image-l2t43iu6uk",
    "torch1.11-cu113": "base-image-l374uiucui",
    "torch1.10-cu113": "base-image-u9r24vthlk",
}


class AutoDLError(RuntimeError):
    """AutoDL 返回非 Success 时抛出，保留 request_id 便于提工单。"""

    def __init__(self, msg: str, code: str = "", request_id: str = ""):
        super().__init__(f"[{code}] {msg} (request_id={request_id})")
        self.code = code
        self.request_id = request_id


def as_compute_error(exc: AutoDLError) -> ComputeError:
    """把平台的私有异常翻成统一错误语义。

    为什么必须翻：``execute.py`` 的「换下一家」逻辑只认 :class:`ComputeError`
    的 ``kind``。AutoDL 抛自己的 ``AutoDLError`` 时，凭证错、缺货、配额满
    全都被当成未知异常直接上抛——**跨平台兜底形同虚设**。

    映射依据（按 AutoDL 实际返回码，2026-11 实测）::

        AuthorizeFailed      凭证无效/未实名 → AUTH
        余额/欠费              → BALANCE
        库存/售罄              → CAPACITY
        配额                  → QUOTA
        其余                  → UNKNOWN（保留原文与 request_id）
    """
    text = f"{exc.code} {exc}".lower()
    kind = ErrorKind.UNKNOWN
    # 实名认证要先判：它的文案里也有"未完成…才可使用"，容易被归到 AUTH，
    # 而两者的处理动作完全不同（一个换 token，一个去实名）。
    if "realname" in text or "实名" in text:
        kind = ErrorKind.REALNAME
    elif "authorize" in text or "login" in text or "token" in text:
        kind = ErrorKind.AUTH
    elif "balance" in text or "余额" in text or "欠费" in text:
        kind = ErrorKind.BALANCE
    elif "stock" in text or "库存" in text or "售罄" in text or "capacity" in text:
        kind = ErrorKind.CAPACITY
    elif "quota" in text or "配额" in text:
        kind = ErrorKind.QUOTA
    elif "timeout" in text or "超时" in text:
        kind = ErrorKind.TIMEOUT
    return ComputeError(str(exc), kind, "autodl", code=exc.code)


class AutoDLClient:
    """AutoDL 容器实例 Pro API 的同步客户端。

    Example
    -------
    >>> c = AutoDLClient(token="你的开发者Token")
    >>> c.balance()                      # 余额（元）
    128.5
    >>> uuid = c.create("4090-48G", start_command="sleep 7200")
    >>> c.wait_running(uuid)
    >>> c.release(uuid)
    """

    def __init__(self, token: str, base_url: str = DEFAULT_BASE, timeout: int = 30):
        if not token:
            raise ValueError("需要 AutoDL 开发者 Token（控制台 → 账号 → 设置 → 开发者Token）")
        self.token = token
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self._s = requests.Session()          # 跟随系统代理（trust_env 默认 True）
        self._direct = requests.Session()     # 强制直连
        self._direct.trust_env = False
        headers = {"Authorization": token, "Content-Type": "application/json"}
        self._s.headers.update(headers)
        self._direct.headers.update(headers)

    # ---------------------------------------------------------------- 底层调用

    def _call(self, method: str, path: str, **kw) -> Any:
        """统一发请求并拆 envelope；只返回 ``data``。"""
        url = f"{self.base}{path}"
        # 平台要求 POST **必须带 body**：不带时返回 RequestParameterIsWrong
        # （而不是 AuthorizeFailed），看起来像凭证问题，实际是请求格式问题。
        # 实测 2026-11：POST /wallet/balance 无 body → RequestParameterIsWrong，
        # 带 json={} → Success。这里统一兜住，免得每个方法都要记得写 body。
        if method.upper() == "POST" and "json" not in kw and "data" not in kw:
            kw["json"] = {}
        # 双通道自动回退：本机代理经常 502（Tunnel connection failed），
        # 而直连 api.autodl.com 稳定；反过来在别的环境里可能只有代理能解析。
        # 与其赌一种策略，不如两条都试——反正失败的那条不会返回假数据。
        resp = None
        errors: list[str] = []
        for sess, label in ((self._s, "经代理"), (self._direct, "直连")):
            try:
                resp = sess.request(method, url, timeout=self.timeout, **kw)
                resp.raise_for_status()
                break
            except requests.RequestException as exc:
                errors.append(f"{label}: {type(exc).__name__}")
                resp = None
        if resp is None:
            raise AutoDLError("网络请求失败（代理与直连都不通）：" + "；".join(errors))

        body = resp.json()
        if body.get("code") != "Success":
            raise AutoDLError(
                body.get("msg", "未知错误"),
                code=body.get("code", ""),
                request_id=body.get("request_id", ""),
            )
        return body.get("data")

    # ---------------------------------------------------------------- 账户

    def balance(self) -> float:
        """账户余额（元）。"""
        data = self._call("POST", "/api/v1/dev/wallet/balance")
        return round(data.get("assets", 0) / 1000, 2)

    # ---------------------------------------------------------------- 实例

    def create(
        self,
        gpu_spec: str = "4090-48G",
        image: str = "torch2.0-cu118",
        gpu_count: int = 1,
        data_centers: list[str] | None = None,
        disk_gb: int = 0,
        name: str = "kunai-job",
        start_command: str = "sleep 7200",
        cuda_v_from: int = 118,
    ) -> str:
        """创建按量计费实例，返回 ``instance_uuid``。

        Parameters
        ----------
        gpu_spec
            见 ``GPU_SPECS`` 的键，或直接传官方规格 ID（如 ``v-48g``）。
        image
            见 ``IMAGES`` 的键，或直接传 ``image-xxxx`` / ``base-image-xxxx``。
        start_command
            开机即执行的命令。**这是整个代理方案的枢纽**：默认 ``sleep 7200``
            把实例保活 2 小时，客户端随后通过 Jupyter 通道注入真正的任务并触发。
        """
        known_ids = set(GPU_SPECS.values())
        spec = GPU_SPECS.get(gpu_spec)
        if spec is None and gpu_spec in known_ids:
            spec = gpu_spec                 # 允许直接传平台规格 ID
        if spec is None:
            # 曾经这里写的是 GPU_SPECS.get(k, k)：把卡名原样当 UUID 传上去，
            # 平台回「算力配置规格不存在」，排查时完全看不出是本地映射缺了一项。
            raise AutoDLError(
                f"平台没有这个算力规格：{gpu_spec}。可用规格：{', '.join(sorted(known_ids))}")
        img = IMAGES.get(image, image)
        body = {
            "req_gpu_amount": gpu_count,
            "expand_system_disk_by_gb": disk_gb,
            "gpu_spec_uuid": spec,
            "image_uuid": img,
            "cuda_v_from": cuda_v_from,
            "instance_name": name,
            "start_command": start_command,
        }
        if data_centers:
            body["data_center_list"] = data_centers
        return self._call("POST", "/api/v1/dev/instance/pro/create", json=body)

    def snapshot(self, uuid: str) -> dict:
        """实例详情：含 ssh 命令、root 密码、jupyter 域名与 token、实时单价。

        关键字段
        --------
        ``jupyter_domain`` / ``jupyter_token`` → 用于走 HTTP 传文件（无需 paramiko）
        ``payg_price`` → 折后单价，单位 0.001 元/时
        """
        data = self._call(
            "GET", "/api/v1/dev/instance/pro/snapshot", params={"instance_uuid": uuid}
        )
        if data and "payg_price" in data:
            data["price_yuan_per_hour"] = round(data["payg_price"] / 1000, 3)
        return data

    def status(self, uuid: str) -> str:
        """实例状态字符串，常见值：``running`` / ``shutdown`` / ``creating``。"""
        return self._call(
            "GET", "/api/v1/dev/instance/pro/status", params={"instance_uuid": uuid}
        )

    def wait_running(self, uuid: str, timeout: int = 300, interval: int = 5) -> bool:
        """轮询到 running。实测开机 65–90 秒，给 300 秒余量。"""
        import time

        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.status(uuid) == "running":
                return True
            time.sleep(interval)
        raise AutoDLError(f"实例 {uuid} 启动超时（>{timeout}s），检查配额或镜像")

    def power_on(self, uuid: str, start_command: str | None = None) -> None:
        body: dict[str, Any] = {"instance_uuid": uuid, "payload": "gpu"}
        if start_command:
            body["start_command"] = start_command
        self._call("POST", "/api/v1/dev/instance/pro/power_on", json=body)

    def power_off(self, uuid: str) -> None:
        """关机。**必须先关机再释放。**"""
        self._call(
            "POST", "/api/v1/dev/instance/pro/power_off", json={"instance_uuid": uuid}
        )

    def release(self, uuid: str) -> None:
        """释放实例（销毁）。调用前请确保已关机。"""
        self._call(
            "POST", "/api/v1/dev/instance/pro/release", json={"instance_uuid": uuid}
        )

    def list_instances(self, page: int = 1, size: int = 20) -> dict:
        return self._call(
            "POST",
            "/api/v1/dev/instance/pro/list",
            json={"page_index": page, "page_size": size},
        )

    # ---------------------------------------------------------------- 镜像

    def save_image(self, uuid: str, image_name: str) -> str:
        """把当前实例环境固化成私有镜像，下次直接复用，免去重装依赖。"""
        return self._call(
            "POST",
            "/api/v1/dev/instance/pro/image/save",
            json={"instance_uuid": uuid, "image_name": image_name},
        )

    def list_images(self, page: int = 1, size: int = 20) -> dict:
        return self._call(
            "POST",
            "/api/v1/dev/instance/pro/image/private/list",
            json={"page_index": page, "page_size": size},
        )


# ====================================================================== 适配层


class AutoDLProvider(ComputeProvider):
    """把 :class:`AutoDLClient` 适配成统一的 ``ComputeProvider``。

    关键差异：**没有 exec 接口**，所以 ``supports_exec=False``、``needs_watchdog=True``，
    任务只能走 ``runner.ComputeJob`` 的守候通道（start_command + Jupyter 文件通道）。

    定位说明：AutoDL 是「用户已经有账号」时摩擦最小的通道，但执行链路的可靠性
    弱于 CompShare。所以路由默认把它排在 CompShare 之后，一旦通道探测失败就换家。
    """

    name = "autodl"
    label = "AutoDL"
    supports_exec = False
    supports_capacity_check = False
    supports_spot = True
    needs_watchdog = True

    def __init__(self, token: str = "", base_url: str = DEFAULT_BASE,
                 image: str = "torch2.0-cu118", **kw):
        self.token = token
        self.image = image
        self.client = AutoDLClient(token=token, base_url=base_url) if token else None

    # ------------------------------------------------------------------ 账户

    def balance(self) -> float:
        if self.client is None:
            raise ValueError("未配置 AutoDL 开发者 Token")
        return self.client.balance()

    def healthcheck(self) -> tuple[bool, str]:
        try:
            bal = self.balance()
        except (AutoDLError, ValueError) as exc:
            return False, str(exc)
        return True, f"凭证可用，余额 ¥{bal:.2f}"

    # ------------------------------------------------------------------ 实例

    def create(self, spec):
        from .provider import Instance

        if self.client is None:
            raise AutoDLError("未配置 AutoDL 开发者 Token")
        uuid = self.client.create(
            gpu_spec=spec.gpu,
            image=spec.image or self.image,
            gpu_count=spec.count,
            disk_gb=spec.disk_gb if spec.disk_gb > 100 else 0,
            price_limit=spec.price_limit,
            name=spec.name,
            start_command=f"sleep {int(spec.max_hours * 3600)}",
        )
        info = self.client.snapshot(uuid)
        return Instance(
            provider=self.name,
            id=uuid,
            status="creating",
            price_per_hour=info.get("price_yuan_per_hour", 0.0),
            raw=info,
        )

    def _run_via_ssh(self, script: str, files: dict[str, bytes], spec, timeout: int):
        """开卡 → SSH 执行 → 收产物 → 释放。"""
        import time as _t
        import uuid as _uuid

        from . import ssh_runner
        from .provider import CloudRun, ComputeError, ErrorKind

        inst = None
        t0 = _t.time()
        price = 0.0
        try:
            inst = self.client.create(
                gpu_spec=spec.gpu,
                image=spec.image or self.image,
                gpu_count=max(int(spec.count or 1), 1),
                disk_gb=spec.disk_gb if spec.disk_gb > 100 else 0,
            price_limit=spec.price_limit,
                name=spec.name,
                # 保活：SSH 通道不需要守候脚本，只要实例别在中途关机
                start_command=f"sleep {int(timeout) + 900}")
            self.client.wait_running(inst, timeout=180)
            info = self.client.snapshot(inst)
            price = float(info.get("price_yuan_per_hour") or 0.0)
            check_hourly_rate(price, spec.price_limit)

            runner = ssh_runner.from_instance(info)
            ok, msg = runner.ready()
            if not ok:
                raise ComputeError(f"SSH 通道不可用：{msg}", ErrorKind.CHANNEL, "autodl")

            workdir = f"/root/autodl-nas/kunai/jobs/{_uuid.uuid4().hex[:12]}"
            res = runner.run(script, files, workdir, timeout=timeout)
            elapsed = _t.time() - t0
            return CloudRun(
                ok=res.ok, log=res.log, files=res.files,
                elapsed_s=round(elapsed, 1),
                cost_yuan=round(elapsed / 3600 * price, 2),
                instance_id=inst, price_per_hour=price,
            )
        except AutoDLError as exc:
            raise as_compute_error(exc) from exc
        finally:
            if inst:
                self._terminate(inst)

    def _terminate(self, inst: str, tries: int = 5) -> bool:
        """关机并释放，直到平台确认。

        为什么要循环：``release`` 要求实例**已经关机**，刚发完 power_off 就 release
        会失败（实测留下一个 shutdown 状态的实例，虽然不烧钱但占配额）。
        这里先确认状态，再释放，失败重试。
        """
        import time as _t

        for _ in range(tries):
            try:
                st = self.client.status(inst)
            except AutoDLError:
                st = ""
            if st != "shutdown":
                try:
                    self.client.power_off(inst)
                except AutoDLError:
                    pass
                _t.sleep(4)
            try:
                self.client.release(inst)
                return True
            except AutoDLError:
                _t.sleep(5)
        return False

    def describe(self, instance_id: str):
        from .provider import Instance

        if self.client is None:
            raise AutoDLError("未配置 AutoDL 开发者 Token")
        return Instance(provider=self.name, id=instance_id, status=self.client.status(instance_id))

    def destroy(self, inst) -> None:
        if self.client is None:
            return
        for action in (self.client.power_off, self.client.release):
            try:
                action(inst.id)
            except Exception:  # noqa: BLE001 - 回收失败不掩盖主流程异常
                import time as _t

                _t.sleep(2)

    # ---------------------------------------------------------- 守候通道执行

    def run_remote(self, script: str, files: dict[str, bytes] | None = None,
                   spec=None, timeout: int = 3600, staged: list | None = None):
        """走 :class:`~.runner.ComputeJob`，即 start_command + Jupyter 通道。

        ``staged`` 是上层为 GB 级数据准备好的「远端取数方式」（对象存储 URL / 共享盘）。
        守候通道只经 Jupyter 传文件，**不支持 staged**：静默忽略会让远端缺文件、
        报一个看不出原因的 FileNotFoundError，所以这里直接拒绝并说明换哪条路。
        """
        from .provider import CloudRun, ComputeError, ErrorKind, InstanceSpec
        from .runner import ComputeJob

        if staged:
            raise ComputeError(
                "AutoDL 守候通道不支持对象存储分片（staged）：请把数据控制在"
                "内联上限内，或改用 CompShare（支持 curl 拉预签名地址）",
                ErrorKind.CHANNEL, "autodl")
        spec = spec or InstanceSpec()

        # ---- 优先 SSH 通道 ----------------------------------------------
        # 实测（2026-11-29）：AutoDL Pro 实例上，通过 Jupyter 上传的文件
        # 与 SSH 登录后看到的**不是同一套文件系统**（Jupyter 传的 run.sh，SSH 里不存在；
        # start_command 写的 state.txt，Jupyter 里也看不到）。守候通道的前提不成立。
        # 加上镜像里 `python` 不在非登录 shell 的 PATH（要 bash -lc 才有 conda），
        # 守候脚本必然失败。所以这里默认走 SSH：pscp 传文件 + ssh 执行 + 打包回产物。
        from . import ssh_runner

        if ssh_runner.available():
            return self._run_via_ssh(script, files or {}, spec, timeout)

        job = ComputeJob(
            self.client,
            gpu_spec=spec.gpu,
            image=spec.image or self.image,
            disk_gb=spec.disk_gb if spec.disk_gb > 100 else 0,
            price_limit=spec.price_limit,
        )
        try:
            res = job.run(script, files or {}, timeout=timeout)
        except AutoDLError as exc:
            # 翻成统一语义，否则凭证错/缺货在 execute 眼里都是「未知异常」，
            # 既不会换下一家，也拿不到 actionable 建议。
            raise as_compute_error(exc) from exc
        return CloudRun(
            ok=res.ok,
            log=res.log,
            files=res.files,
            elapsed_s=res.elapsed_s,
            cost_yuan=res.cost_yuan,
            instance_id=job._inst or "",
        )


REGISTRY.register(AutoDLProvider)
