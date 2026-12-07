# Utilities
| Repository | Status |
| -- | -- |
| java-pipelines | [![Merge Dependabot PR](https://github.com/derBobby/java-pipelines/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-pipelines/actions/workflows/dependabot-automerge.yml) |


# Libraries
| Repository | Status |
| -- | -- |
| java-utilities | [![CD](https://github.com/derBobby/java-utilities/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-utilities/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-utilities/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-utilities/actions/workflows/dependabot-automerge.yml) |
| java-spring-web-utilities | [![CD](https://github.com/derBobby/java-spring-web-utilities/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-spring-web-utilities/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-spring-web-utilities/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-spring-web-utilities/actions/workflows/dependabot-automerge.yml) |
| java-nextcloud-connector | [![CD](https://github.com/derBobby/java-nextcloud-connector/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-nextcloud-connector/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-nextcloud-connector/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-nextcloud-connector/actions/workflows/dependabot-automerge.yml) |
| java-pretix-connector | [![CD](https://github.com/derBobby/java-pretix-connector/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-pretix-connector/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-pretix-connector/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-pretix-connector/actions/workflows/dependabot-automerge.yml) |
| java-signal-connector | [![CD](https://github.com/derBobby/java-signal-connector/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-signal-connector/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-signal-connector/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-signal-connector/actions/workflows/dependabot-automerge.yml) |
| java-mail-connector | [![CD](https://github.com/derBobby/java-mail-connector/actions/workflows/test-and-publish.yml/badge.svg)](https://github.com/derBobby/java-mail-connector/actions/workflows/test-and-publish.yml) [![Merge Dependabot PR](https://github.com/derBobby/java-mail-connector/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/java-mail-connector/actions/workflows/dependabot-automerge.yml) |


# Applications
| Repository | Status |
| -- | -- |
| p2nc-integrator | [![CD](https://github.com/derBobby/p2nc-integrator/actions/workflows/test-and-deploy.yml/badge.svg)](https://github.com/derBobby/p2nc-integrator/actions/workflows/test-and-deploy.yml) [![Merge Dependabot PR](https://github.com/derBobby/p2nc-integrator/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/p2nc-integrator/actions/workflows/dependabot-automerge.yml) [![Deploy](https://github.com/derBobby/p2nc-integrator/actions/workflows/deploy.yml/badge.svg)](https://github.com/derBobby/p2nc-integrator/actions/workflows/deploy.yml) |
| p2signal-notification | [![CD](https://github.com/derBobby/p2signal-notification/actions/workflows/test-and-deploy.yml/badge.svg)](https://github.com/derBobby/p2signal-notification/actions/workflows/test-and-deploy.yml) [![Merge Dependabot PR](https://github.com/derBobby/p2signal-notification/actions/workflows/dependabot-automerge.yml/badge.svg)](https://github.com/derBobby/p2signal-notification/actions/workflows/dependabot-automerge.yml) [![Deploy](https://github.com/derBobby/p2signal-notification/actions/workflows/deploy.yml/badge.svg)](https://github.com/derBobby/p2signal-notification/actions/workflows/deploy.yml) |

# Tested image releases on GitHub.com

An application calls `release-candidate.yml` on a push to `develop` and
`promote-release.yml` on a fast-forward push to `main`. Both workflow files are
in `.github/workflows/`. Use the same full commit SHA of this repository for
both calls. The workflows load their own implementation at that SHA.

## Caller workflow

Install this workflow in the application repository, substituting the reviewed
40-character workflow SHA in both jobs. Set the repository variables
`ZOT_REGISTRY` (hostname and optional port) and `RELEASE_IMAGES`. For example,
the latter can contain the following JSON, with paths relative to the application root:

```json
{
  "example/backend": {"context": ".", "dockerfile": "docker/backend/Dockerfile"},
  "example/frontend": {"context": ".", "dockerfile": "docker/frontend/Dockerfile"}
}
```

```yaml
name: Release
on:
  push:
    branches: [develop, main]
permissions:
  contents: write
jobs:
  test:
    if: github.ref == 'refs/heads/develop'
    uses: derBobby/java-pipelines/.github/workflows/release-candidate.yml@REPLACE_WITH_FULL_SHA
    with:
      registry: ${{ vars.ZOT_REGISTRY }}
      images: ${{ vars.RELEASE_IMAGES }}
    secrets:
      REGISTRY_USER: ${{ secrets.REGISTRY_USER }}
      REGISTRY_PASSWORD: ${{ secrets.REGISTRY_PASSWORD }}
      DEPLOY_CONFIG: ${{ secrets.DEPLOY_CONFIG }}
  prod:
    if: github.ref == 'refs/heads/main'
    uses: derBobby/java-pipelines/.github/workflows/promote-release.yml@REPLACE_WITH_FULL_SHA
    with:
      registry: ${{ vars.ZOT_REGISTRY }}
      images: ${{ vars.RELEASE_IMAGES }}
    secrets:
      REGISTRY_USER: ${{ secrets.REGISTRY_USER }}
      REGISTRY_PASSWORD: ${{ secrets.REGISTRY_PASSWORD }}
      DEPLOY_CONFIG: ${{ secrets.DEPLOY_CONFIG }}
```

The runner needs network access to the registry and deployment adapter's target.
Configure the caller's TEST and PROD GitHub environments with the matching branch
restrictions. Protect the release branches, the application adapter and the
`v*` Git tag namespace: allow release automation to create tags and restrict
other writers, updates and deletion. The annotated RC tag is trusted evidence
of successful TEST. Give the registry credentials access to the configured
image repositories and reserve their version tags for the release automation.
Keep tagged manifests and their referenced blobs for as long as a release may
be promoted or redeployed.

## Deployment adapter and output

The caller supplies an executable `.github/scripts/deploy-and-verify`. The
workflow calls it from the application root with two arguments: `TEST` or
`PROD`, followed by the path to a JSON receipt. The optional `DEPLOY_CONFIG`
secret is passed to the adapter as an environment variable. The adapter deploys
each entry in `images` as `<repository>@<digest>`, waits for the application
checks and exits zero only after they pass. It must support repeated calls
with the same receipt. The transport, including SSH, belongs to the adapter.

Both workflows return the successful receipt as the `receipt` job output.
A skipped release returns an empty output. A receipt looks like this (digests
and the application commit are shortened here for readability):

```json
{
  "schema": 1,
  "repository": "example/app",
  "commit": "abc123...",
  "base": "1.3.0",
  "version": "1.4.0",
  "candidate": "1.4.0-rc.2",
  "images": {
    "zot.example.org/example/backend": "sha256:0123...",
    "zot.example.org/example/frontend": "sha256:abcd..."
  }
}
```

## Versioning, promotion and retries

- On TEST, Python Commitizen calculates the next stable version from Conventional
  Commits since the highest reachable stable `vX.Y.Z` tag (starting at `0.0.0`
  for a new application). An increment produces `X.Y.Z-rc.N`, starting at 1.
  The workflow builds each image once per attempt and deploys its digest.
  After verification it pushes the receipt as an annotated RC Git tag and
  gives the registry images the matching RC alias. No release commit is needed.
- On PROD, the workflow looks up the RC attached to the exact application
  commit. It validates the repository, commit, image set and digests before
  reserving the version with a Git tag, adding the stable image aliases and calling the adapter. A newer
  RC on TEST can coexist with the selected commit. A changed stable baseline
  requires a fresh RC on develop. A failed PROD adapter can be retried with
  the same release. The stable Git tag records publication; the workflow result
  records deployment success.
- Candidate qualification and promotion share a repository-scoped queue.
  Runs superseded on their own branch skip work. Once a TEST receipt exists,
  retries can recover missing image aliases without rebuilding. Existing aliases
  are checked against the receipt before any missing aliases are added.
  A conflicting alias stops the release. Every pushed build can leave a temporary
  `build-RUN_ID-RUN_ATTEMPT` tag until registry retention removes it.

## Local checks

With Git, Python 3.11+ and `commitizen==4.10.0` on PATH, run
`python3 -m unittest discover -s tests -v`. For the registry integration check
also install Docker Buildx and `crane` v0.20.7. Run
`python3 tests/smoke_registry.py 127.0.0.1:PORT` against a disposable local
registry reachable from both the host and the builder. The check creates two
scratch images, verifies their stable digests and exercises a conflicting tag.
