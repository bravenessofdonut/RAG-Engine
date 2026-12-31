"""Only registered prefix and exact paths are routable. No application imports."""
import asyncio
import re
from urllib.parse import urlsplit
import httpx

HOP = {b"connection",b"transfer-encoding",b"upgrade",b"proxy-authorization",
       b"keep-alive",b"te",b"trailer",b"proxy-authenticate",b"proxy-connection"}


def validate(route):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", route["ticket"]):
        raise ValueError("Invalid route ticket")
    if not re.fullmatch(r"/[a-z][a-z0-9-]{0,47}",route["prefix"]):
        raise ValueError("Invalid route")
    if not isinstance(route["port"],int) or not 1024 <= route["port"] <= 65535:
        raise ValueError("Invalid loopback port")
    for p in route["exact"]:
        if not re.fullmatch(r"/\.well-known/[a-z0-9_-]+"+route["prefix"]+r"(/[a-z0-9_-]+)*",p):
            raise ValueError("Invalid discovery path")


def match(routes,path):
    for route in routes:
        prefix=route["prefix"]
        if path in route["exact"]:
            return route,path
        if path==prefix or path.startswith(prefix+"/"):
            return route,path[len(prefix):] or "/"
    return None,None


def clean(headers):
    skip=HOP.copy()
    for k,v in headers:
        if k.lower()==b"connection":
            skip.update(x.strip().lower() for x in v.split(b","))
    return [(k.lower(),v) for k,v in headers if k.lower() not in skip]


async def reject(send,code):
    await send(dict(type="http.response.start",status=code,headers=[]))
    await send(dict(type="http.response.body",body=b""))


def gateway(cfg,channels):
    host=urlsplit(cfg["origin"]).netloc.encode()
    async def proxy(scope,receive,send):
        if scope["type"]!="http":
            return
        headers=scope["headers"]
        if [v.lower() for k,v in headers if k==b"host"] != [host]:
            return await reject(send,403)
        raw=scope["raw_path"]
        if not re.fullmatch(rb"/[a-zA-Z0-9._~/-]*",raw) or any(
                p in (b".",b"..") for p in raw.split(b"/")) or b"//" in raw:
            return await reject(send,400)
        route,path=match([v.route for v in channels.copy().values()],raw.decode())
        if route is None:
            return await reject(send,404)
        body=bytearray()
        while True:
            event=await receive()
            if event["type"]=="http.disconnect":
                return
            body.extend(event.get("body",b""))
            if len(body)>2097152:
                return await reject(send,413)
            if not event.get("more_body"):
                break
        fields=[(k,v) for k,v in clean(headers) if k not in
                (b"host",b"content-length",b"forwarded",b"x-routegate") and
                not k.startswith(b"x-forwarded-")]
        fields.extend([(b"host",host),(b"x-routegate",route["ticket"].encode())])
        target=httpx.URL("http://127.0.0.1:"+str(route["port"])+path,
                         query=scope["query_string"] or None)

        async def forward():
            started=False
            try:
                async with httpx.AsyncClient(trust_env=False,follow_redirects=False,
                        timeout=httpx.Timeout(120,connect=4)) as client:
                    async with client.stream(scope["method"],target,headers=fields,
                                             content=bytes(body)) as res:
                        await send(dict(type="http.response.start",status=res.status_code,
                                        headers=clean(res.headers.raw)))
                        started=True
                        async for chunk in res.aiter_raw():
                            await send(dict(type="http.response.body",body=chunk,more_body=True))
                        await send(dict(type="http.response.body",body=b""))
            except httpx.HTTPError:
                if not started:
                    await reject(send,502)
                else:
                    raise

        async def disconnected():
            while (await receive())["type"]!="http.disconnect":
                pass
        tasks=[asyncio.create_task(f()) for f in (forward,disconnected)]
        try:
            done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
    return proxy
