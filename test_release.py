import hashlib
import unittest
from unittest.mock import patch

import release


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY=release.REPO, GITHUB_EVENT_NAME="push",
                        GITHUB_REF="refs/heads/ship/v1.2.7", GITHUB_SHA="abc")
        name = "PoggyTFT-Setup-x64-1.2.7.msi"
        sha = hashlib.sha256(b"msi").hexdigest()
        self.candidate = dict(tag="v1.2.7", sha256=sha, size=3)
        self.asset = dict(name=name, id=4, state="uploaded", size=3, digest="sha256:" + sha,
                          browser_download_url=f"https://github.com/{release.REPO}/releases/download/v1.2.7/{name}")
        self.draft = dict(id=8, tag_name="v1.2.7", assets=[self.asset], draft=True, prerelease=False,
                          target_commitish="main", immutable=False, html_url="test")
        self.latest = dict(id=7, tag_name="v1.2.6", draft=False, prerelease=False)
        self.writes = []
        self.head = "abc"

        def api(path, *args):
            if path == "releases/8" and args:
                self.writes.append(args)
                self.latest = dict(self.draft, draft=False, immutable=True)
                return self.latest
            return {"": {"visibility": "public"}, "releases?per_page=100": [self.latest, self.draft],
                    "git/ref/heads/main": {"object": {"sha": self.head}},
                    "releases/8": self.draft, "releases/latest": self.latest}[path]

        self.enterContext(patch.object(release, "api", api))
        self.download = self.enterContext(patch.object(release.subprocess, "check_output", return_value=b"msi"))

    def test_check_never_publishes(self):
        self.env["GITHUB_REF"] = "refs/heads/main"
        self.asset["browser_download_url"] = "https://github.com/example/releases/download/untagged-123/example.msi"
        release.run(self.candidate, False, self.env)
        self.assertEqual(self.download.call_args.args[0][2], f"repos/{release.REPO}/releases/assets/4")
        self.reject()

    def test_public_asset_must_have_the_updater_address(self):
        self.asset["browser_download_url"] = "https://github.com/example/releases/download/untagged-123/example.msi"
        with self.assertRaisesRegex(ValueError, "public asset address"):
            release.check_asset(dict(self.draft, draft=False), "v1.2.7", self.candidate["sha256"], 3)

    def reject(self):
        with self.assertRaises(ValueError):
            release.run(self.candidate, True, self.env)
        self.assertFalse(self.writes)

    def test_exact_request(self):
        release.run(self.candidate, True, self.env)
        self.assertEqual(self.writes, [("-X", "PATCH", "-F", "draft=false", "-f", "make_latest=true")])

    def test_manual_tag(self):
        self.env.update(GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
                        REQUESTED_TAG="v1.2.6")
        self.reject()
        self.env.update(REQUESTED_TAG="v1.2.7")
        release.run(self.candidate, True, self.env)
        self.assertEqual(len(self.writes), 1)

    def test_wrong_bytes_or_metadata(self):
        self.download.return_value = b"bad"
        self.reject()
        self.download.return_value = b"msi"
        self.asset["digest"] = "sha256:" + "a" * 64
        self.reject()

    def test_no_extra_assets(self):
        self.draft["assets"].append(dict(name="source.zip"))
        self.reject()

    def test_stale_request(self):
        self.head = "different"
        self.reject()

    def test_downgrade(self):
        self.latest["tag_name"] = "v1.2.8"
        self.reject()

    def test_bad_versions(self):
        for tag in ("v1.02.3", "v1.0.65536", "v256.0.0", "1.2.7", "v1.2.7-beta"):
            with self.assertRaises(ValueError):
                release.version(tag)
