import asyncio
import fcntl
import json
import shlex
import time
from pathlib import Path

from pier.agents.installed.base import with_prompt_template
from pier.agents.installed.mini_swe_agent import MiniSweAgent

MODEL = "muse-glimmer-1.5"


class MuseMini(MiniSweAgent):
    def __init__(self, *args, effort="xhigh", run_id="run", **kwargs):
        super().__init__(*args, **kwargs)
        self.effort, self.run_id = effort, run_id

    def install_spec(self):
        return None

    def get_version_command(self):
        return "/opt/muse/msa/bin/python3 -c 'import importlib.metadata as m; print(m.version(\"mini-swe-agent\"))'"

    async def setup(self, environment):
        result = await environment.exec(command=self.get_version_command())
        self._version = (result.stdout or "").strip().splitlines()[-1]
        self.gpu = open(Path(__file__).parent / "gpu.lock", "w")
        while True:
            try:
                fcntl.flock(self.gpu, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                await asyncio.sleep(1)

    def config(self):
        return {
            "agent": {"cost_limit": 0},
            "model": {"model_name": f"openai/{MODEL}", "cost_tracking": "ignore_errors", "context_window": 176000, "model_kwargs": {
                "api_base": f"http://127.0.0.1:18200/{self.run_id}/v1", "api_key": "x",
                "reasoning_effort": self.effort, "allowed_openai_params": ["reasoning_effort"],
                "max_tokens": 32000, "timeout": 3600,
            }},
        }

    @with_prompt_template
    async def run(self, instruction, environment, context):
        started = time.time()
        try:
            await self.solve(instruction, environment)
        finally:
            self.gpu.close()
            (self.logs_dir / "timing.json").write_text(json.dumps({"started": started, "finished": time.time()}))

    async def solve(self, instruction, environment):
        config = shlex.quote(json.dumps(self.config()))
        await self.exec_as_agent(environment, command=f"mkdir -p /tmp/muse /logs/agent && echo {config} > /tmp/muse/config.yaml && /opt/muse/relay 18200 /opt/muse-sock/muse.sock")
        env = {"MSWEA_CONFIGURED": "true", "MSWEA_COST_TRACKING": "ignore_errors", "LITELLM_LOCAL_MODEL_COST_MAP": "true", "MSWEA_SILENT_STARTUP": "1"}
        try:
            await self.exec_as_agent(
                environment,
                command=(
                    f"/opt/muse/msa/bin/python3 -m minisweagent.run.mini --yolo --exit-immediately --task={shlex.quote(instruction)} "
                    "-c mini.yaml -c /tmp/muse/config.yaml --output=/logs/agent/trajectory.json "
                    "2>&1 </dev/null | tee /logs/agent/mini.txt"
                ),
                env=env,
            )
        finally:
            for name in ("trajectory.json", "mini.txt"):
                await environment.download_file(f"/logs/agent/{name}", self.logs_dir / name)

    def populate_context_post_run(self, context):
        pass
