"""Orchestrate one application's candidate and promotion from its checked-out commit."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = rf"{NUMBER}\.{NUMBER}\.{NUMBER}"
RC = rf"({VERSION})-rc\.([1-9][0-9]*)"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
IMAGE_PATH = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*")


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def tags(*options):
    return output("git", "tag", "--list", *options).splitlines()


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True) + "\n")


def load(path):
    return json.loads(path.read_text())


def config():
    images = json.loads(os.environ["IMAGES"])
    registry = os.environ["REGISTRY"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*(?::[0-9]+)?", registry):
        raise ValueError("registry must be a hostname with optional port")
    if not isinstance(images, dict) or not images:
        raise ValueError("images must map registry repository paths to build settings")
    for image, build in images.items():
        if not IMAGE_PATH.fullmatch(image) or not isinstance(build, dict):
            raise ValueError(f"invalid image definition: {image}")
        if set(build) != {"context", "dockerfile"}:
            raise ValueError(f"{image} requires context and dockerfile")
        for key in build:
            path = Path(build[key]).resolve()
            if not path.is_relative_to(Path.cwd()) or not (
                path.is_dir() if key == "context" else path.is_file()
            ):
                raise ValueError(f"invalid {key} for {image}")
    return {f"{registry}/{name}": build for name, build in images.items()}


def latest_stable():
    versions = [name[1:] for name in tags("--merged", "HEAD") if re.fullmatch("v" + VERSION, name)]
    return max(versions, key=lambda version: tuple(map(int, version.split("."))), default=None)


def next_version(stable, directory):
    settings = directory / ".cz.toml"
    settings.write_text(
        '[tool.commitizen]\nname = "cz_conventional_commits"\n'
        'version_scheme = "semver2"\ntag_format = "v$version"\n'
        f'version = "{stable or "0.0.0"}"\n'
    )
    result = subprocess.run(
        ["cz", "--config", str(settings), "bump", "--yes", "--get-next"],
        stdout=subprocess.PIPE, text=True,
    )
    if result.returncode in (3, 21):  # No new commits, or no conventional version increment.
        return None
    result.check_returncode()
    version = result.stdout.strip()
    if not re.fullmatch(VERSION, version):
        raise ValueError(f"unexpected Commitizen version: {version}")
    return version


def candidates():
    result = []
    for tag in tags("--points-at", "HEAD"):
        match = re.fullmatch("v" + RC, tag)
        if match:
            numbers = tuple(map(int, match[1].split("."))) + (int(match[2]),)
            result.append((numbers, tag))
    return [tag for _, tag in sorted(result, reverse=True)]


def read_receipt(tag, repositories):
    if output("git", "cat-file", "-t", f"refs/tags/{tag}") != "tag":
        raise ValueError(f"{tag} must be an annotated TEST receipt")
    receipt = json.loads(output("git", "tag", "-l", tag, "--format=%(contents)"))
    expected = {
        "schema": 1, "repository": os.environ["GITHUB_REPOSITORY"],
        "commit": output("git", "rev-parse", "HEAD"), "candidate": tag[1:],
        "version": tag[1:].split("-rc.")[0],
    }
    if any(receipt.get(k) != v for k, v in expected.items()):
        raise ValueError(f"TEST receipt does not match {tag}, repository or commit")
    images = receipt.get("images")
    if not isinstance(images, dict) or images.keys() != repositories.keys():
        raise ValueError("TEST receipt does not contain the configured image set")
    if not all(isinstance(d, str) and DIGEST.fullmatch(d) for d in images.values()):
        raise ValueError("TEST receipt contains an invalid digest")
    return receipt


def plan_candidate(directory):
    repositories = config()
    stable = latest_stable()
    version = next_version(stable, directory)
    if version is None:
        print("No release-relevant changes")
        return
    for tag in candidates():
        if tag.startswith(f"v{version}-rc."):
            receipt = read_receipt(tag, repositories)
            if "base" in receipt and receipt["base"] == stable:
                save(directory / "receipt.json", receipt)
                print(f"{tag} already passed TEST")
                return
    pattern = rf"v{re.escape(version)}-rc\.([1-9][0-9]*)"
    counters = [int(m[1]) for tag in tags(f"v{version}-rc.*") if (m := re.fullmatch(pattern, tag))]
    candidate = f"{version}-rc.{max(counters, default=0) + 1}"
    save(directory / "plan.json", {
        "schema": 1, "repository": os.environ["GITHUB_REPOSITORY"],
        "commit": output("git", "rev-parse", "HEAD"),
        "version": version, "candidate": candidate, "base": stable,
    })


def build(directory):
    receipt = load(directory / "plan.json")
    images = {}
    for repository, settings in config().items():
        metadata = directory / "build-metadata.json"
        staging = f"build-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}"
        subprocess.run(["docker", "buildx", "build", "--push", "--metadata-file", str(metadata),
                        "--tag", f"{repository}:{staging}", "--file", settings["dockerfile"],
                        settings["context"]], check=True)
        digest = load(metadata)["containerimage.digest"]
        if not DIGEST.fullmatch(digest):
            raise ValueError(f"invalid build digest for {repository}")
        images[repository] = digest
    receipt["images"] = images
    save(directory / "receipt.json", receipt)


def plan_promotion(directory):
    repositories = config()
    selected = candidates()
    if not selected:
        raise ValueError("no successful TEST receipt for this exact commit")
    receipt = read_receipt(selected[0], repositories)
    stable = latest_stable()
    tag = "v" + receipt["version"]
    if tag in tags(tag):
        if output("git", "rev-parse", f"refs/tags/{tag}^{{commit}}") != receipt["commit"]:
            raise ValueError(f"{tag} already belongs to another commit; qualify a new RC")
        if json.loads(output("git", "tag", "-l", tag, "--format=%(contents)")) != receipt:
            raise ValueError(f"{tag} already has a different receipt")
    elif "base" not in receipt or stable != receipt["base"]:
        raise ValueError("stable baseline has changed; qualify a new RC on develop")
    save(directory / "receipt.json", receipt)


def registry_tags(directory, stage, *, check_only=False):
    receipt = load(directory / "receipt.json")
    alias = receipt["candidate"] if stage == "TEST" else receipt["version"]
    missing = []
    # Check every source and destination before adding the first alias.
    for repository, digest in receipt["images"].items():
        source = f"{repository}@{digest}"
        if output("crane", "digest", source) != digest:
            raise ValueError(f"registry digest mismatch: {source}")
        if alias in output("crane", "ls", repository).splitlines():
            if output("crane", "digest", f"{repository}:{alias}") != digest:
                raise ValueError(f"conflicting registry tag: {repository}:{alias}")
        else:
            missing.append((repository, digest))
    if check_only:
        return
    for repository, digest in missing:
        subprocess.run(["crane", "tag", f"{repository}@{digest}", alias], check=True)
        if output("crane", "digest", f"{repository}:{alias}") != digest:
            raise ValueError(f"registry returned different content for {repository}:{alias}")


def publish(directory, stage):
    receipt = load(directory / "receipt.json")
    tag = "v" + receipt["candidate" if stage == "TEST" else "version"]
    if tag not in tags(tag):
        subprocess.run(["git", "-c", "user.name=github-actions[bot]", "-c",
                        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                        "tag", "-a", tag, receipt["commit"], "-F", str(directory / "receipt.json")],
                       check=True)
    subprocess.run(["git", "push", "origin", f"refs/tags/{tag}"], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["candidate", "build", "promotion", "verify", "aliases", "publish"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--stage", choices=("TEST", "PROD"))
    args = parser.parse_args()
    args.directory.mkdir(exist_ok=True, parents=True)
    if args.command in ("verify", "aliases", "publish"):
        if not args.stage:
            parser.error("--stage is required")
        if args.command == "publish":
            publish(args.directory, args.stage)
        else:
            registry_tags(args.directory, args.stage, check_only=args.command == "verify")
    else:
        {"candidate": plan_candidate, "build": build, "promotion": plan_promotion}[args.command](args.directory)


if __name__ == "__main__":
    main()
