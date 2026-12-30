"""The three CrewAI tools, bound to one repository. Every real run is logged."""
import json
from datetime import datetime, timezone

from crewai.tools import tool

import github_client as gh


def run_logged(log: list, name: str, source: str, func, *args):
    entry = {"time": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
             "tool": name, "by": source, "status": "success"}
    try:
        return func(*args)
    except gh.GitHubError as exc:
        entry["status"] = str(exc)
        raise
    finally:
        log.append(entry)


def build_tools(owner: str, repo: str, log: list) -> list:
    def call(name, func) -> str:
        try:
            result = run_logged(log, name, "agent", func, owner, repo)
        except gh.GitHubError as exc:
            return f"Tool error: {exc}"
        return result[:12000] if isinstance(result, str) else json.dumps(result)

    @tool("Repository Info Tool")
    def info_tool() -> str:
        """Get name, description, owner, stars, forks and open issue count."""
        return call("Repository Info", gh.repo_info)

    @tool("Language Analyzer Tool")
    def language_tool() -> str:
        """Get programming languages as bytes of code per language."""
        return call("Language Analyzer", gh.languages)

    @tool("README Reader Tool")
    def readme_tool() -> str:
        """Fetch and decode the README so it can be summarized (may be truncated)."""
        return call("README Reader", gh.readme)

    return [info_tool, language_tool, readme_tool]
