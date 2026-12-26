"""Local OpenAI chat gateway. Only accepted chat requests lease GPU time."""
import asyncio
import contextlib
import json
import math
import os
from pathlib import Path
import re
import time

from aiohttp import ClientError, ClientSession, ClientTimeout, web

ROOT = Path.home() / 'inference'
RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))
UNIT = 'qwen4-lab.service'
MODEL = 'muse-glimmer-1.5'
# Advertise image support before wake so clients can attach the first image.
VISION = ROOT / 'models/muse/vision/mmproj-Muse-Glimmer-1.5-30B-Q4_K_M.gguf'
CARD = dict(id=MODEL, object='model', owned_by='seppia', created=1796511847,
            max_model_len=131072, input_modalities=['text', 'image'] if VISION.is_file() else ['text'])
DEFAULT = ['seppia', '131072', 'dflash2', '15']
CHAT = '/v1/chat/completions'
ERRORS = (ClientError, TimeoutError, ValueError, OSError)


async def command(*args):
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.DEVNULL)
    return await proc.wait() == 0


def error(message):
    return {'error': {'message': message, 'type': 'server_error', 'code': 'unavailable'}}


class Gateway:
    def __init__(self, idle=1800, base='http://127.0.0.1:18003', runtime=RUNTIME):
        self.base, self.idle = base, idle
        self.runtime = runtime
        self.pause = runtime / 'qwen4-paused'
        self.state = 'paused' if self.pause.exists() else 'sleeping'
        self.lock = asyncio.Lock()
        self.active = 0
        self.last = time.monotonic()
        self.retry_after = 0
        self.ping = 8

    def remaining(self):
        return max(0, math.ceil(self.last + self.idle - time.monotonic()))

    async def probe(self, path='/health'):
        try:
            async with self.client.get(self.base + path, timeout=ClientTimeout(total=3)) as resp:
                if resp.status == 200:
                    return await resp.json()
        except ERRORS:
            pass
        return None

    async def running(self):
        return await command('systemctl', '--user', 'is-active', '--quiet', UNIT)

    async def launch(self, config):
        return await command(str(ROOT / 'bin/muse-vision'), *config)

    async def stop(self):
        return await command('systemctl', '--user', 'stop', UNIT)

    async def ready(self, config=None, manual=False):
        # Keep the start in one task even when the first caller drops its connection.
        async with self.lock:
            if self.pause.exists() and not manual:
                raise RuntimeError('Muse is paused. Run qwen4 start or qwen4 sleep on Hermes.')
            if self.state == 'ready' and await self.probe():
                if config:
                    raise RuntimeError('Sleep the running model before changing its configuration.')
                if manual:
                    self.last = time.monotonic()
                return
            if not manual and time.monotonic() < self.retry_after:
                raise RuntimeError('Muse could not start. Retry shortly or check qwen4-demand.service.')
            self.state = 'loading'
            try:
                # Adopt a live transient engine if the gateway itself just restarted.
                adopted = False
                for _ in range(250):
                    if not await self.running():
                        break
                    if await self.probe():
                        adopted = True
                        break
                    await asyncio.sleep(1)
                else:
                    raise RuntimeError('Muse readiness timed out.')
                if not adopted and not await self.launch(config or DEFAULT):
                    raise RuntimeError('Muse could not load. Check available GPU memory and qwen4-demand.service.')
                self.last = time.monotonic()
                self.pause.unlink(missing_ok=True)
                self.state = 'ready'
                print('Engine ready', flush=True)
            finally:
                if self.state == 'loading':
                    self.state = 'paused' if self.pause.exists() else 'sleeping'
                    self.retry_after = time.monotonic() + 10

    async def sleep(self, *, auto=False, pause=False):
        async with self.lock:
            if auto and (self.state != 'ready' or self.remaining()):
                return
            if self.active:
                if auto:
                    return
                raise RuntimeError('A prompt is still active. Try again when it finishes.')
            if await self.running():
                info = await self.probe()
                # A disconnected HTTP client can leave the engine finishing a generation.
                if not info or info.get('running', True) or info.get('waiting', 1) or self.active:
                    if auto:
                        self.last = time.monotonic()
                        return
                    raise RuntimeError('Engine busy or health unknown. No shutdown performed.')
                self.state = 'stopping'
                if not await self.stop():
                    self.state = 'ready'
                    raise RuntimeError('Engine shutdown failed.')
            if pause:
                self.pause.touch(mode=0o600)
            else:
                self.pause.unlink(missing_ok=True)
            self.retry_after = 0
            self.state = 'paused' if pause else 'sleeping'
            print('Idle timeout' if auto else 'Manual unload', self.state, flush=True)

    async def timer(self):
        while True:
            await asyncio.sleep(min(5, self.remaining() or 1) if self.state == 'ready' else 2)
            if self.state == 'ready' and not self.active and not self.remaining():
                try:
                    await self.sleep(auto=True)
                except (RuntimeError, OSError) as exc:
                    print('Idle shutdown deferred', exc, flush=True)
                    await asyncio.sleep(10)

    async def control(self, req):
        action = req.match_info['action']
        args = await req.json()
        if not isinstance(args, list) or not all(isinstance(s, str) and re.fullmatch('[a-zA-Z0-9_-]+', s) for s in args):
            raise web.HTTPBadRequest()
        try:
            if action in ('sleep', 'stop'):
                await self.sleep(pause=action == 'stop')
            elif action in ('start', 'wake', 'seppia', 'tq'):
                config = [action, *args] if action in ('seppia', 'tq') else None
                await self.ready(config, manual=action != 'wake')
            elif action != 'status':
                raise web.HTTPNotFound()
        except RuntimeError as exc:
            return web.Response(status=409, text=str(exc) + '\n')
        label = self.state
        if self.active:
            label += f' ({self.active} active or pending)'
        elif self.state == 'ready':
            label += f' (sleep in {self.remaining()}s)'
        return web.Response(text=f'Muse Glimmer 1.5 · {label} · idle limit {self.idle}s\n')

    async def metadata(self, req):
        path = req.path.rstrip('/')
        if path in ('', '/index.html'):
            return web.FileResponse(ROOT / 'tailnet/index.html')
        if path not in ('/health', '/v1/stats', '/v1/logs', '/v1/models', '/v1/models/' + MODEL):
            raise web.HTTPNotFound()
        if self.state == 'ready':
            data = await self.probe(path)
            if data is not None:
                if path in ('/health', '/v1/stats'):
                    data['lifecycle'] = 'ready'
                    data['idle_remaining_s'] = None if self.active else self.remaining()
                return web.json_response(data)
            if not await self.running() and self.state == 'ready' and not self.lock.locked():
                self.state = 'sleeping'
        if path == '/v1/models':
            return web.json_response(dict(object='list', data=[CARD]))
        if path.startswith('/v1/models/'):
            return web.json_response(CARD)
        if path == '/v1/logs':
            return web.json_response({'logs': []})
        state = 'unavailable' if self.state == 'ready' else self.state
        return web.json_response(dict(status=state, lifecycle=state, model=MODEL, running=False,
                                      has_vision='image' in CARD['input_modalities'],
                                      waiting=self.active, kv={'max_tokens': CARD['max_model_len']}))

    async def begin(self, req, raw):
        # A disconnected request must not cancel a load shared with other callers.
        loading = asyncio.create_task(self.ready())
        try:
            await asyncio.shield(loading)
        except asyncio.CancelledError:
            def consume_result(task):
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    task.result()
            loading.add_done_callback(consume_result)
            raise
        if req.transport is None or req.transport.is_closing():
            raise ConnectionResetError()
        return await self.client.post(self.base + CHAT, data=raw, allow_redirects=False,
                                      headers={'Content-Type': 'application/json'})

    async def disconnected(self, req):
        while req.transport is not None and not req.transport.is_closing():
            await asyncio.sleep(.25)

    async def chat(self, req):
        raw = await req.read()
        if self.active >= 6:
            return web.json_response(error('Muse queue is full. Retry shortly.'), status=429)
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict) or not isinstance(body.get('messages'), list) or not body['messages']:
            return web.json_response(error('Expected a nonempty messages array.'), status=400)
        if body.get('model', MODEL) != MODEL:
            return web.json_response(error('Unknown model. Use ' + MODEL), status=404)
        if self.pause.exists():
            return web.json_response(error('Muse is manually paused on Hermes.'), status=503)
        streaming = body.get('stream') is True
        del body
        out = web.StreamResponse(headers={'Content-Type': 'text/event-stream',
                                        'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
        self.active += 1
        pending = asyncio.create_task(self.begin(req, raw))
        disconnected = asyncio.create_task(self.disconnected(req))
        upstream = None
        try:
            # Comments keep OpenAI SSE clients alive without generating tokens or fake deltas.
            delay = 1
            while not pending.done():
                done, _ = await asyncio.wait(
                    [pending, disconnected], timeout=delay if streaming else None,
                    return_when=asyncio.FIRST_COMPLETED)
                if disconnected in done:
                    raise ConnectionResetError('client disconnected')
                if pending in done:
                    break
                if streaming:
                    if not out.prepared:
                        await out.prepare(req)
                    await out.write(b': waiting for Muse\n\n')
                    delay = self.ping
            upstream = await pending
            if not out.prepared:
                out = web.StreamResponse(status=upstream.status, headers={
                    'Content-Type': upstream.headers.get('Content-Type', 'application/json'),
                    'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
                await out.prepare(req)
            elif upstream.status != 200:
                try:
                    problem = (await upstream.json())['error']['message']
                except (*ERRORS, KeyError, TypeError):
                    problem = 'Muse rejected the request.'
                raise RuntimeError(problem)
            # Seppia can send headers before a long prefill. Insert pings only between
            # complete SSE events, never inside a JSON delta or a split UTF-8 character.
            sse = streaming and upstream.content_type == 'text/event-stream'
            tail = b'\n\n'
            while True:
                reading = asyncio.create_task(upstream.content.readany())
                try:
                    while True:
                        can_ping = sse and tail.endswith((b'\n\n', b'\r\n\r\n'))
                        done, _ = await asyncio.wait(
                            [reading, disconnected], timeout=self.ping if can_ping else None,
                            return_when=asyncio.FIRST_COMPLETED)
                        if disconnected in done:
                            if reading.done():
                                with contextlib.suppress(asyncio.CancelledError, Exception):
                                    reading.result()
                            raise ConnectionResetError('client disconnected')
                        if reading in done:
                            chunk = await reading
                            break
                        await out.write(b': Muse working\n\n')
                finally:
                    if not reading.done():
                        reading.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await reading
                if not chunk:
                    break
                await out.write(chunk)
                tail = (tail + chunk)[-4:]
            await out.write_eof()
            return out
        except (RuntimeError, *ERRORS) as exc:
            message = str(exc) if isinstance(exc, RuntimeError) else 'Connection to Muse interrupted.'
            if not out.prepared:
                return web.json_response(error(message), status=503)
            if not streaming:
                if req.transport:
                    req.transport.close()
                return out
            with contextlib.suppress(ConnectionError, RuntimeError):
                await out.write(b'data: ' + json.dumps(error(message)).encode() + b'\n\ndata: [DONE]\n\n')
            return out
        finally:
            disconnected.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await disconnected
            # Stop the upstream request; the shielded shared model load can finish.
            if upstream is None:
                if not pending.done():
                    pending.cancel()
                with contextlib.suppress(asyncio.CancelledError, *ERRORS, RuntimeError):
                    upstream = await pending
            if upstream is not None:
                upstream.close()
            self.last = time.monotonic()
            self.active -= 1

    async def lifecycle(self, app):
        async with ClientSession(timeout=ClientTimeout(total=None, sock_connect=4, sock_read=1800)) as self.client:
            if await self.running():
                self.state = 'ready'
            task = asyncio.create_task(self.timer())
            control = web.Application(client_max_size=4096)
            control.router.add_post('/{action}', self.control)
            runner = web.AppRunner(control, access_log=None)
            await runner.setup()
            await web.UnixSite(runner, str(self.runtime / 'qwen4-control.sock')).start()
            try:
                yield
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                await runner.cleanup()

    def application(self):
        app = web.Application(client_max_size=8 * 1024 * 1024)
        app.cleanup_ctx.append(self.lifecycle)
        app.router.add_get('/{path:.*}', self.metadata)
        app.router.add_post(CHAT, self.chat)
        app.router.add_post(CHAT + '/', self.chat)
        return app


if __name__ == '__main__':
    gateway = Gateway(idle=int(os.getenv('QWEN4_IDLE_SECONDS', '1800')))
    web.run_app(gateway.application(), host='127.0.0.1', port=8003, access_log=None,
                shutdown_timeout=35, handler_cancellation=False)
