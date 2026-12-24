"""Bounded, on-demand native ViP audio session. GPL-3.0-or-later.

Protocol implementation: ttmx/comelit-vip (see vendor/LICENSE).
No recordings, background calls, or door commands are used here.
"""

import base64
import binascii
import queue
import socket
import threading
import time

from .vendor.viper import ViperClient


class AudioSession:
    def __init__(self, config, emit, client_factory=ViperClient):
        self.config, self.emit = config, emit
        self.client = client_factory(config["host"], timeout=8)
        self.stream = None
        self.stop_event = threading.Event()
        self.talking = False
        self.talk_epoch = 0
        self.tx = queue.Queue(maxsize=2)
        self.lock = threading.Lock()
        self.created = self.last_seen = time.monotonic()
        self.last_chunk = 0
        self.ready = False
        self.rx_frames = self.tx_frames = 0

    def start(self):
        threading.Thread(target=self._watchdog, daemon=True).start()
        threading.Thread(target=self._run, daemon=True).start()

    def heartbeat(self):
        self.last_seen = time.monotonic()

    def talk(self, enabled):
        with self.lock:
            self.talk_epoch += 1
            self.talking = enabled and self.ready and not self.stop_event.is_set()
            if not self.talking:
                while not self.tx.empty():
                    try:
                        self.tx.get_nowait()
                    except queue.Empty:
                        break

    def send(self, encoded):
        if not isinstance(encoded, str) or len(encoded) > 2136:
            raise ValueError("Invalid audio chunk")
        try:
            pcm = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ValueError("Invalid audio encoding") from None
        if not pcm or len(pcm) > 1600 or len(pcm) % 320:
            raise ValueError("Audio must contain 20–100 ms PCM16LE at 8 kHz")
        now = time.monotonic()
        if now - self.last_chunk < len(pcm) / 16000 * 0.75:
            raise ValueError("Audio rate exceeded")
        with self.lock:
            if not self.talking:
                raise ValueError("Microphone is not enabled")
            try:
                self.tx.put_nowait((self.talk_epoch, pcm))
            except queue.Full:
                raise ValueError("Audio queue full") from None
            self.last_chunk = now
        self.heartbeat()

    def close(self):
        self.stop_event.set()
        self.talk(False)
        # Interrupt a blocked handshake/receive immediately, even before ready.
        sock = self.client.sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.client.close()

    def _watchdog(self):
        while not self.stop_event.wait(1):
            now = time.monotonic()
            if now - self.created > 180 or now - self.last_seen > 20:
                self.close()
            elif not self.ready and now - self.created > 15:
                self.close()

    def _run(self):
        try:
            self.client.connect()
            if self.stop_event.is_set():
                return
            self.client.authenticate(self.config["token"])
            self.client.get_configuration("none")
            if self.stop_event.is_set():
                return
            self.stream = self.client.open_video_stream(
                self.config["source"], self.config["entrance"], tries=12
            )
            self.stream.enable_audio()
            if self.stop_event.is_set():
                return
            self.ready = True
            self.emit({"state": "listening", "sample_rate": 8000})
            threading.Thread(target=self._transmit, daemon=True).start()
            buf = bytearray()
            for pcm in self.stream.audio():
                if self.stop_event.is_set():
                    break
                self.rx_frames += 1
                buf.extend(pcm)
                while len(buf) >= 1280:
                    self.emit({"pcm": base64.b64encode(buf[:1280]).decode()})
                    del buf[:1280]
        except Exception as exc:
            if not self.stop_event.is_set():
                # Upstream exceptions may contain responses/tokens: never expose str(exc).
                self.emit({"state": "error", "error": type(exc).__name__})
        finally:
            self.ready = False
            if self.stream and not self.stop_event.is_set():
                try:
                    self.stream.close()
                except Exception:
                    pass
            self.close()
            self.emit(
                {
                    "state": "closed",
                    "rx_frames": self.rx_frames,
                    "tx_frames": self.tx_frames,
                }
            )

    def _transmit(self):
        try:
            while not self.stop_event.is_set():
                try:
                    epoch, pcm = self.tx.get(timeout=0.1)
                except queue.Empty:
                    continue
                for off in range(0, len(pcm), 320):
                    with self.lock:
                        if (
                            not self.talking
                            or self.stop_event.is_set()
                            or self.talk_epoch != epoch
                        ):
                            break
                    self.stream.send_audio_pcm(pcm[off : off + 320], paced=False)
                    self.tx_frames += 1
                    if self.stop_event.wait(0.02):
                        break
        except Exception:
            self.close()
