"""Check the locally tested MSI against its draft. Only an explicit ship request publishes."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

REPO = "PogChan/PoggyTFT-Downloads"
LIMIT = 200 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version(tag):
    require(isinstance(tag, str) and re.fullmatch(r"v(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,4})", tag),
            "Expected a tag like v1.2.7")
    parts = tuple(map(int, tag[1:].split(".")))
    require(all(x <= n for x, n in zip(parts, (255, 255, 65535))), "Version outside MSI range")
    return parts


def api(path, *args):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}".rstrip("/"), *args], timeout=40))


def check_asset(release, tag, sha, size):
    require(release["tag_name"] == tag and release["prerelease"] is False, "Wrong tag or prerelease")
    require(len(release["assets"]) == 1, "Attach exactly one Windows installer")
    asset = release["assets"][0]
    name = f"PoggyTFT-Setup-x64-{tag[1:]}.msi"
    require(asset["state"] == "uploaded" and asset["name"] == name and asset["size"] == size
            and asset["digest"] == "sha256:" + sha, "The installer differs from the tested build")
    # The draft's temporary browser link uses an untagged ID. Fetch its bytes
    # only by numeric asset ID through GitHub. Enforce the updater URL once live.
    if not release["draft"]:
        require(asset["browser_download_url"] == f"https://github.com/{REPO}/releases/download/{tag}/{name}",
                "Unexpected public asset address")
    return asset


def check_request(tag, env):
    if env["GITHUB_EVENT_NAME"] == "push":
        require(env["GITHUB_REF"] == "refs/heads/ship/" + tag, "Ship branch must match candidate")
    else:
        require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_REF"] == "refs/heads/main"
                and env.get("REQUESTED_TAG") == tag, "Explicit tag required on main")


def run(candidate, publish, env):
    require(env["GITHUB_REPOSITORY"] == REPO and api("")["visibility"] == "public",
            "Only the public downloads repository is supported")
    if candidate is None:
        require(not publish, "No candidate")
        print("Workflow checks passed. No installer requested.")
        return
    tag, sha, size = (candidate[k] for k in ("tag", "sha256", "size"))
    current = version(tag)
    require(re.fullmatch("[0-9a-f]{64}", sha) and type(size) is int and 0 < size <= LIMIT,
            "Invalid size or SHA-256")
    if publish:
        check_request(tag, env)
    releases = api("releases?per_page=100")
    matches = [r for r in releases if r["tag_name"] == tag]
    if len(matches) != 1:
        drafts = [r for r in releases if r["draft"]]
        named = [r for r in drafts if r.get("name") == f"PoggyTFT {tag[1:]} for Windows"]
        raise ValueError(f"Expected one release matching {tag}. Saw {len(drafts)} drafts, "
                         f"{len(named)} with matching title and {sum(len(r['assets']) for r in named)} attached files.")
    release = matches[0]
    asset = check_asset(release, tag, sha, size)
    if not release["draft"]:
        require(release["immutable"] is True and api("releases/latest")["id"] == release["id"],
                "Published version is not locked and latest")
        print(tag, "already published and locked")
        return
    require(release["target_commitish"] == "main", "Draft must target main")
    stable = [r for r in releases if not r["draft"] and not r["prerelease"]]
    require(stable or len(releases) < 100, "Cannot establish the latest stable release")
    if stable:
        require(current > version(api("releases/latest")["tag_name"]) and
                all(current > version(r["tag_name"]) for r in stable), "Refusing downgrade")
    data = subprocess.check_output(["gh", "api", f"repos/{REPO}/releases/assets/{int(asset['id'])}",
                                    "-H", "Accept: application/octet-stream"], timeout=90)
    require(len(data) == size and hashlib.sha256(data).hexdigest() == sha,
            "Downloaded draft bytes differ from the local installer")
    print(tag, "installer verified", size, "bytes")
    if not publish:
        return
    require(api("git/ref/heads/main")["object"]["sha"] == env["GITHUB_SHA"], "Stale release request")
    path = f"releases/{int(release['id'])}"
    fresh = api(path)
    require(fresh["draft"] is True and fresh["target_commitish"] == "main" and
            check_asset(fresh, tag, sha, size)["id"] == asset["id"], "Draft changed during verification")
    api(path, "-X", "PATCH", "-F", "draft=false", "-f", "make_latest=true")
    for attempt in range(6):
        live = api("releases/latest")
        if live["id"] == release["id"] and live["immutable"] is True and live["draft"] is False:
            check_asset(live, tag, sha, size)
            print("Published and locked", live["html_url"])
            return
        time.sleep(3)
    raise RuntimeError("Check the published release. GitHub did not confirm locked latest status.")


if __name__ == "__main__":
    path = Path("candidate.json")
    run(json.loads(path.read_text()) if path.exists() else None, sys.argv[1:] == ["--publish"], os.environ)
