"""Release contract tests with real Git history and Commitizen (cz must be on PATH)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/release"))
import pipeline


class ReleaseContract(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        repo = root / "app"
        repo.mkdir()
        self.state = root / "state"
        self.state.mkdir()
        before = Path.cwd()
        os.chdir(repo)
        self.addCleanup(os.chdir, before)
        self.git("init", "-q")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.org")
        remote = root / "origin.git"
        self.git("init", "--bare", "-q", str(remote))
        self.git("remote", "add", "origin", str(remote))
        self.images = {name: {"context": ".", "dockerfile": "Dockerfile"} for name in ("api", "ui")}
        environment = patch.dict(os.environ, GITHUB_REPOSITORY="example/app",
                                 REGISTRY="zot.example.org", IMAGES=json.dumps(self.images))
        environment.start()
        self.addCleanup(environment.stop)
        Path("Dockerfile").write_text("FROM scratch\n")
        self.git("add", "Dockerfile")
        self.commit("feat: first feature")

    def git(self, *args):
        return pipeline.output("git", *args)

    def commit(self, message):
        self.git("commit", "--allow-empty", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def candidate(self):
        pipeline.plan_candidate(self.state)
        return pipeline.load(self.state / "plan.json")

    def qualify(self, digit="1"):
        record = self.candidate()
        record["images"] = {repo: "sha256:" + digit * 64 for repo in pipeline.config()}
        pipeline.save(self.state / "receipt.json", record)
        pipeline.publish(self.state, "TEST")
        return record

    def test_promote_older_tested_candidate_and_retry(self):
        first = self.qualify()
        self.commit("fix: second candidate")
        second = self.qualify("2")
        self.assertEqual(second["candidate"], "0.1.0-rc.2")
        self.git("checkout", "-q", first["commit"])
        pipeline.plan_promotion(self.state)
        self.assertEqual(pipeline.load(self.state / "receipt.json"), first)
        pipeline.publish(self.state, "PROD")
        pipeline.plan_promotion(self.state)
        pipeline.publish(self.state, "PROD")
        self.git("checkout", "-q", second["commit"])
        with self.assertRaisesRegex(ValueError, "already belongs to another commit"):
            pipeline.plan_promotion(self.state)
        self.assertEqual(self.candidate()["candidate"], "0.1.1-rc.1")
        self.assertEqual(self.git("rev-parse", "v0.1.0^{commit}"), first["commit"])

    def test_requalify_minor_candidate_after_earlier_patch_is_promoted(self):
        self.git("tag", "v1.0.0")
        self.commit("fix: patch candidate")
        patch_release = self.qualify()
        self.commit("feat: minor candidate")
        minor = self.qualify("2")
        self.git("checkout", "-q", patch_release["commit"])
        pipeline.plan_promotion(self.state)
        pipeline.publish(self.state, "PROD")
        self.git("checkout", "-q", minor["commit"])
        with self.assertRaisesRegex(ValueError, "baseline has changed"):
            pipeline.plan_promotion(self.state)
        updated = self.qualify("3")
        self.assertEqual(updated["candidate"], "1.1.0-rc.2")
        self.assertEqual(updated["base"], "1.0.1")
        pipeline.plan_promotion(self.state)
        self.assertEqual(pipeline.load(self.state / "receipt.json"), updated)

    def test_no_proof_for_failed_test_or_another_commit(self):
        self.candidate()  # A build plan alone is not evidence that TEST passed.
        with self.assertRaisesRegex(ValueError, "no successful TEST"):
            pipeline.plan_promotion(self.state)
        self.qualify()
        self.commit("fix: untested")
        with self.assertRaisesRegex(ValueError, "no successful TEST"):
            pipeline.plan_promotion(self.state)

    def test_receipt_must_cover_every_image_and_commit(self):
        record = self.candidate()
        tag = "v" + record["candidate"]
        for mutation, error in [
            ({"images": {}}, "image set"),
            ({"images": {name: "latest" for name in pipeline.config()}}, "invalid digest"),
            ({"commit": "f" * 40}, "commit"),
        ]:
            with self.subTest(error=error):
                self.git("tag", "-fa", tag, "-m", json.dumps(record | mutation))
                with self.assertRaisesRegex(ValueError, error):
                    pipeline.plan_promotion(self.state)

    def test_retry_reuses_test_receipt(self):
        first = self.qualify()
        (self.state / "plan.json").unlink()
        pipeline.plan_candidate(self.state)
        self.assertFalse((self.state / "plan.json").exists())
        self.assertEqual(pipeline.load(self.state / "receipt.json"), first)

    def test_docs_after_release_and_no_new_commits_skip_build(self):
        self.git("tag", "v1.2.3")
        pipeline.plan_candidate(self.state)
        self.commit("docs: example")
        pipeline.plan_candidate(self.state)
        self.assertFalse((self.state / "plan.json").exists())


if __name__ == "__main__":
    unittest.main()
