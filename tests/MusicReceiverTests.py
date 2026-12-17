"""音乐接收器隔离测试：使用替身播放器核查鉴权、去重、控制归属及多实例保护。

注册参数无；不调用酷狗、真实音频或模型API，不修改生产任务与凭据。
"""

import json
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.MediaLayer.MusicPlayer import MusicPlayer
from src.MediaLayer.MusicServer import MusicServer


class MusicReceiverTests(unittest.TestCase):
    """验证远控协议边界与播放状态只被唯一实例修改。"""

    def setUp(self):
        """无参数；使用现有ffplay路径构造但不启动播放器。"""
        import shutil
        self.player = MusicPlayer({"ffplay": shutil.which("ffplay") or
                                  r"E:\ffmpeg-2025-03-31-git-35c091f4b7-essentials_build\bin\ffplay.exe"})

    def test_duplicate_request_does_not_play_twice(self):
        """无参数；同一播放请求只执行一次，相同ID不同内容明确冲突。"""
        data = {"action": "play", "requestId": "once", "url": "https://audio.kugou.com/song.mp3"}
        with patch.object(self.player, "start_playback") as start:
            self.player.execute_request(data)
            self.assertTrue(self.player.execute_request(data)["duplicate"])
            self.assertEqual(start.call_count, 1)
            self.assertTrue(self.player.execute_request({**data, "url": "https://audio.kugou.com/other.mp3"})["conflict"])

    def test_old_playback_cannot_stop_new_playback(self):
        """无参数；旧队列不得停止另一个请求已替换的新曲目。"""
        self.player.state["playbackId"] = "new"
        with patch.object(self.player, "stop_playback") as stop:
            result = self.player.execute_request({"action": "stop", "requestId": "stop1", "expectedPlaybackId": "old"})
            self.assertTrue(result["conflict"])
            stop.assert_not_called()

    def test_block_unsafe_url(self):
        """无参数；拒绝本地文件、任意域名、白名单伪装和非公网DNS地址。"""
        for url in ("file:///C:/test", "http://127.0.0.1/a", "https://kugou.com.evil.test/a"):
            with self.assertRaises(ValueError):
                self.player.validate_url(url)
        with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 80))]):
            with self.assertRaises(ValueError):
                self.player.validate_url("https://audio.kugou.com/a")

    def test_explicit_pause_is_idempotent(self):
        """无参数；已经暂停的进程再次暂停，不触发反向继续。"""
        with patch("subprocess.Popen") as ctor:
            proc = ctor.return_value
            proc.poll.return_value = None
            self.player.proc = proc
            self.player.state["paused"] = True
            self.player.set_paused(True)
            self.assertTrue(self.player.state["paused"])

    def test_receiver_auth_size_and_single_instance(self):
        """无参数；真实回环HTTP测试鉴权、请求上限及独占端口，不启动播放器。"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "MusicConfig.json"
            path.write_text(json.dumps({"token": "a" * 48, "port": 0,
                                        "ffplay": self.player.ffplay, "maxBodyBytes": 128}), encoding="utf-8")
            with MusicServer(path) as server:
                port = server.server_address[1]
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    url = "http://127.0.0.1:%d/v1/music" % port
                    req = urllib.request.Request(url, data=b'{"action":"status"}')
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        opener.open(req, timeout=3)
                    self.assertEqual(error.exception.code, 401)
                    req.add_header("Authorization", "Bearer " + "a" * 48)
                    with opener.open(req, timeout=3) as response:
                        self.assertTrue(json.load(response)["ok"])
                    req = urllib.request.Request(url, data=b" " * 129,
                        headers={"Authorization": "Bearer " + "a" * 48})
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        opener.open(req, timeout=3)
                    self.assertEqual(error.exception.code, 413)
                    data = json.loads(path.read_text())
                    data["port"] = port
                    path.write_text(json.dumps(data))
                    with self.assertRaises(OSError):
                        MusicServer(path)
                finally:
                    server.shutdown()
                    thread.join(3)


if __name__ == "__main__":
    unittest.main()
