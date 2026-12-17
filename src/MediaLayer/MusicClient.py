"""本机音乐客户端：SSH命令调用此客户端，将指令送入用户会话中的回环接收器。

注册参数 config 为本机私有配置；timeout 默认12秒，不自动重试写操作。
令牌在本机读取，不经命令行、模型上下文或跨设备传输。
"""

import json
import urllib.error
import urllib.request
from pathlib import Path


class MusicClient:
    """向本机唯一接收器发送JSON指令并返回真实结果。"""

    def __init__(self, config):
        """config 为配置文件路径；只允许连接127.0.0.1，忽略环境HTTP代理。"""
        self.config = json.loads(Path(config).read_text(encoding="utf-8-sig"))

    def send_request(self, data):
        """data 为音乐指令对象；返回播放器结果，接收器离线时明确失败。"""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            "http://127.0.0.1:%d/v1/music" % int(self.config.get("port", 17863)),
            data=body, headers={"Authorization": "Bearer " + self.config["token"],
                                "Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=12) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            return {"ok": False, "error": "本机音乐接口拒绝请求", "httpStatus": exc.code}
        except (OSError, ValueError):
            return {"ok": False, "error": "本机音乐接收器未连接，请检查登录用户及计划任务"}
