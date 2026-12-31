"""Shared, user-scoped ngrok worker. No GUI imports in the child process."""

import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Client, Listener
from contextlib import ExitStack
from urllib.parse import urlsplit

ROOT = Path.home()/".routegate"
ADDRESS = ROOT/"session-v1.json"
LIMIT = 8*1024*1024


def send(conn, value):
    data = json.dumps(value,ensure_ascii=False,allow_nan=False).encode()
    if len(data)>LIMIT:
        raise ValueError("응답 크기 초과")
    conn.send_bytes(data)


def receive(conn):
    return json.loads(conn.recv_bytes(LIMIT).decode())


def identity(data):
    return data["origin"]


def attach(settings, role):
    from filelock import FileLock
    ROOT.mkdir(exist_ok=True,mode=0o700)
    lock=FileLock(str(ROOT/"launch.lock"))
    lock.acquire(timeout=45)
    try:
        child=None
        until=time.monotonic()+40
        while time.monotonic()<until:
            try:
                port,key=json.loads(ADDRESS.read_text(encoding="utf8"))
                conn=Client(("127.0.0.1",port),authkey=bytes.fromhex(key))
            except (FileNotFoundError,ConnectionRefusedError,EOFError,ConnectionResetError):
                if child is None:
                    flags=({"creationflags":subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
                           if os.name=="nt" else {"start_new_session":True})
                    child=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--serve"],
                        stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
                    child.stdin.write(json.dumps(settings).encode())
                    child.stdin.close()
                elif child.poll() is not None:
                    raise RuntimeError("공용 터널을 열지 못했습니다. 기존 ngrok과 도메인 설정을 확인하세요.")
                time.sleep(.15)
                continue
            try:
                send(conn,[role,identity(settings)])
                if not conn.poll(5):
                    raise RuntimeError("공용 터널 응답 대기 초과")
                reply=receive(conn)
                if reply!="ok":
                    raise RuntimeError(reply)
                return conn
            except Exception:
                conn.close()
                raise
        if child is not None and child.poll() is None:
            child.terminate()
        raise RuntimeError("ngrok 연결 시간 초과")
    finally:
        lock.release()


def register(*,origin,token,prefix,port,ticket,exact=()):
    """Return a registration lease. Close it before stopping the upstream."""
    from .proxy import validate
    import re
    if not re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+",origin):
        raise ValueError("Invalid HTTPS origin")
    route=dict(prefix=prefix,port=port,ticket=ticket,exact=list(exact))
    validate(route)
    return Lease(attach(dict(origin=origin,token=token),route))


class Lease:
    def __init__(self, conn):
        self.conn = conn
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.thread.start()

    @property
    def alive(self):
        return not self.stop.is_set() and self.thread.is_alive()

    def watch(self):
        try:
            while not self.stop.is_set():
                if self.conn.poll(.2):
                    if receive(self.conn) != "ping":
                        break
                    send(self.conn, "pong")
        except (EOFError, OSError, ValueError):
            pass
        finally:
            self.stop.set()
            self.conn.close()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1)


class Link:
    def __init__(self,conn):
        self.conn=conn
        self.lock=threading.Lock()
        self.last=time.monotonic()

    def exchange(self,data,timeout=85):
        with self.lock:
            try:
                send(self.conn,data)
                if not self.conn.poll(timeout):
                    raise TimeoutError
                value=receive(self.conn)
                self.last=time.monotonic()
                return value
            except Exception:
                self.conn.close()
                raise


def serve(cfg):
    import ngrok
    import uvicorn
    from filelock import FileLock
    guard=FileLock(str(ROOT/"worker.lock"))
    guard.acquire(timeout=15)
    channels={}
    ready=False
    mutex=threading.Lock()
    try:
        ADDRESS.unlink(missing_ok=True)
        with ExitStack() as stack:
            sock=stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
            server=uvicorn.Server(uvicorn.Config(gateway(cfg,channels),host="127.0.0.1",
                port=port,lifespan="off",proxy_headers=False,access_log=False,log_config=None,ws="none",
                timeout_graceful_shutdown=2))
            thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            stack.callback(setattr,server,"should_exit",True)
            for _ in range(150):
                if server.started:
                    break
                time.sleep(.05)
            if not server.started:
                return
            tunnel=ngrok.forward(f"127.0.0.1:{port}","http",domain=urlsplit(cfg["origin"]).hostname,authtoken=cfg["token"])
            stack.callback(ngrok.disconnect,tunnel.url())
            if tunnel.url().rstrip("/")!=cfg["origin"]:
                return
            key=secrets.token_bytes(32)
            listener=stack.enter_context(Listener(("127.0.0.1",0),authkey=key))
            ready=True

            def accept():
                while ready:
                    conn=None
                    try:
                        conn=listener.accept()
                        if not conn.poll(4):
                            continue
                        route,ident=receive(conn)
                        validate(route)
                        role=route["prefix"]
                        with mutex:
                            if not ready or ident!=identity(cfg):
                                send(conn,"다른 도메인의 터널이 실행 중입니다.")
                                continue
                            previous=channels.get(role)
                            if previous:
                                if previous.lock.locked():
                                    send(conn,"이 앱의 원격 요청이 처리 중입니다.")
                                    continue
                                try:
                                    previous.exchange("ping",2)
                                except Exception:
                                    pass
                                else:
                                    send(conn,"같은 앱이 이미 연결돼 있습니다.")
                                    continue
                            # Publish the route before acknowledging readiness.
                            link=Link(conn)
                            link.route=route
                            channels[role]=link
                            send(conn,"ok")
                            conn=None
                    except Exception:
                        if not ready:
                            return
                    finally:
                        if conn:
                            conn.close()

            threading.Thread(target=accept,daemon=True).start()
            temp=ROOT/("session-"+secrets.token_hex(8))
            with os.fdopen(os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as f:
                json.dump([listener.address[1],key.hex()],f)
            temp.replace(ADDRESS)
            idle=time.monotonic()+12
            while thread.is_alive():
                time.sleep(.45)
                with mutex:
                    for role,link in list(channels.items()):
                        if link.lock.locked() or time.monotonic()-link.last<1:
                            continue
                        try:
                            link.exchange("ping",3)
                        except Exception:
                            channels.pop(role,None)
                    if channels:
                        idle=time.monotonic()+2
                    elif time.monotonic()>=idle:
                        ready=False
                        ADDRESS.unlink(missing_ok=True)
                        break
    finally:
        ready=False
        ADDRESS.unlink(missing_ok=True)
        guard.release()


if __name__=="__main__" and sys.argv[1:]==["--serve"]:
    from proxy import gateway, validate
    serve(json.load(sys.stdin.buffer))
