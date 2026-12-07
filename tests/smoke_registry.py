"""Exercise build and promotion with Docker, crane and a disposable localhost registry."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/release"))
import pipeline


def main(registry):
    if not registry.startswith("127.0.0.1:"):
        raise ValueError("use a disposable registry on loopback")
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "state"
        state.mkdir()
        os.chdir(temp)
        images = {}
        prefix = "integration-" + uuid.uuid4().hex[:12]
        for component in ("api", "ui"):
            context = Path(component)
            context.mkdir()
            (context / "Dockerfile").write_text("FROM scratch\nCOPY service /service\n")
            (context / "service").write_text(component)
            images[f"{prefix}/{component}"] = {"context": component, "dockerfile": f"{component}/Dockerfile"}
        os.environ.update(REGISTRY=registry, IMAGES=json.dumps(images),
                          GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1", GITHUB_REPOSITORY="example/app")
        for args in (["init", "-q"], ["config", "user.name", "test"], ["config", "user.email", "test@example.org"],
                     ["add", "api", "ui"], ["commit", "-qm", "feat: qualify api and ui"]):
            subprocess.run(["git", *args], check=True)
        origin = str(Path(temp) / "origin.git")
        subprocess.run(["git", "init", "--bare", "-q", origin], check=True)
        subprocess.run(["git", "remote", "add", "origin", origin], check=True)
        pipeline.plan_candidate(state)
        pipeline.build(state)
        receipt = pipeline.load(state / "receipt.json")
        assert len(set(receipt["images"].values())) == 2, receipt
        # Simulate the application's successful TEST hook after checking its actual references.
        for repo, digest in receipt["images"].items():
            assert pipeline.output("crane", "digest", f"{repo}@{digest}") == digest
        pipeline.publish(state, "TEST")
        pipeline.registry_tags(state, "TEST")
        pipeline.plan_promotion(state)
        pipeline.registry_tags(state, "PROD", check_only=True)
        for repo in receipt["images"]:
            assert receipt["version"] not in pipeline.output("crane", "ls", repo).splitlines()
        for _ in range(2):
            pipeline.registry_tags(state, "PROD", check_only=True)
            pipeline.publish(state, "PROD")
            pipeline.registry_tags(state, "PROD")
        for repo, digest in receipt["images"].items():
            assert pipeline.output("crane", "digest", f"{repo}:{receipt['version']}") == digest
        # A conflicting existing tag must block promotion without overwriting it.
        first, second = receipt["images"].items()
        subprocess.run(["crane", "copy", f"{first[0]}@{first[1]}", f"{second[0]}:{receipt['version']}"], check=True)
        try:
            pipeline.registry_tags(state, "PROD")
        except ValueError as exc:
            assert "conflicting registry tag" in str(exc), exc
        else:
            raise AssertionError("conflicting PROD alias was accepted")
        print("Verified two distinct built images, both promotions, a retry, and registry conflict rejection.")


if __name__ == "__main__":
    main(sys.argv[1])
