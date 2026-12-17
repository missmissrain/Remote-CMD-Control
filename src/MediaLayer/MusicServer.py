"""本机音乐服务：在当前登录用户会话运行，以独占回环端口防止多个接收器抢播放器。

注册参数 config 为MusicConfig.json路径；仅用Python标准库和已有ffplay，不启动SynLove GUI。
"""

import json
import socket
from http.server import HTTPServer
from pathlib import Path

from src.MediaLayer.MusicPlayer import MusicPlayer
from src.MediaLayer.MusicRequestHandler import MusicRequestHandler


class MusicServer(HTTPServer):
    """独占单线程音乐服务器，所有修改顺序执行。"""

    allow_reuse_address = False

    def __init__(self, config):
        """config 为私有配置文件；令牌必须至少32字符，默认端口17863。"""
        data = json.loads(Path(config).read_text(encoding="utf-8-sig"))
        self.token = str(data.get("token", ""))
        if len(self.token) < 32 or self.token == "GENERATE_LOCALLY":
            raise ValueError("必须先生成本机随机令牌")
        self.max_body = min(int(data.get("maxBodyBytes", 65536)), 65536)
        self.player = MusicPlayer(data)
        super().__init__(("127.0.0.1", int(data.get("port", 17863))), MusicRequestHandler)

    def server_bind(self):
        """无参数；Windows独占端口，第二实例明确启动失败，不复用已有监听地址。"""
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def server_close(self):
        """无参数；关闭服务时先停止自己创建的播放器，再关闭HTTP监听。"""
        try:
            self.player.stop_playback()
        finally:
            super().server_close()
