import os
import json
import shlex
import time

from pier.agents.installed.base import NonZeroAgentExitCodeError, with_prompt_template
from pier.agents.installed.opencode import OpenCode

MODEL = os.environ["MODEL"]


class MuseOpenCode(OpenCode):
    def __init__(self, *args, effort="xhigh", interleaved=True, run_id="run", **kwargs):
        super().__init__(*args, **kwargs)
        self.effort, self.interleaved, self.run_id = (
            effort,
            str(interleaved).lower() == "true",
            run_id,
        )

    def install_spec(self):
        return None

    def get_version_command(self):
        return "/opt/muse/opencode --version"

    async def setup(self, environment):
        result = await environment.exec(command=self.get_version_command())
        self._version = (result.stdout or "").strip().splitlines()[-1]
        if self._version != "opencode v2.7.0":
            raise RuntimeError(f"Unexpected OpenCode version {self._version}")

    def config(self):
        model = {
            "name": MODEL,
            "reasoning": True,
            "tool_call": True,
            "temperature": True,
            "limit": {"context": 131072, "output": 32000},
            "options": {"reasoningEffort": self.effort},
        }
        if self.interleaved:
            model["interleaved"] = {"field": "reasoning_content"}
        return {
            "autoupdate": False,
            "share": "disabled",
            "snapshot": False,
            "permission": "allow",
            "model": f"local/{MODEL}",
            "small_model": f"local/{MODEL}",
            "provider": {
                "local": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "local",
                    "options": {
                        "baseURL": f"http://127.0.0.1:18200/{self.run_id}/v1",
                        "apiKey": "x",
                        "timeout": False,
                    },
                    "models": {MODEL: model},
                }
            },
        }

    @with_prompt_template
    async def run(self, instruction, environment, context):
        started = time.time()
        try:
            await self.solve(instruction, environment)
        finally:
            (self.logs_dir / "timing.json").write_text(
                json.dumps({"started": started, "finished": time.time()})
            )

    async def solve(self, instruction, environment):
        config = shlex.quote(json.dumps(self.config()))
        await self.exec_as_agent(
            environment,
            command=f"mkdir -p ~/.config/opencode && printf %s {config} > ~/.config/opencode/opencode.json && /opt/muse/relay 18200 /opt/muse-sock/muse.sock",
        )
        env = {
            "OPENCODE_DISABLE_MODELS_FETCH": "1",
            "OPENCODE_DISABLE_AUTOUPDATE": "1",
            "OPENCODE_FAKE_VCS": "git",
        }
        if os.getenv("DRY_RUN") == "1":
            await self.exec_as_agent(
                environment,
                command="python3 -c 'import urllib.request as u; assert u.urlopen(\"http://127.0.0.1:18200/health\", timeout=5).status == 204' && git diff --quiet HEAD",
            )
            return
        try:
            await self.exec_as_agent(
                environment,
                command=(
                    f"mkdir -p /logs/agent && PATH=$PATH:/opt/muse /opt/muse/opencode run -m {shlex.quote('local/' + MODEL)} --format json --thinking --title task "
                    f"--standalone --auto -- {shlex.quote(instruction)} "
                    "2>&1 </dev/null | stdbuf -oL tee /logs/agent/opencode.txt"
                ),
                env=env,
            )
        finally:
            await environment.download_file(
                "/logs/agent/opencode.txt", self.logs_dir / "opencode.txt"
            )
        if messages := self._error_messages():
            raise NonZeroAgentExitCodeError(
                "OpenCode emitted error event(s): " + "; ".join(messages[:3])
            )
