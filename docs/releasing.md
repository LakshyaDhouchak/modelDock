# Releasing (maintainers)

Releases are published to PyPI by GitHub Actions using **trusted publishing**, so no PyPI API
token is stored anywhere.

## One-time setup

1. Push the repository to GitHub.
2. In the repository: **Settings → Environments → New environment** named `pypi`. Optionally add
   required reviewers so every release needs approval.
3. On PyPI: **Your projects → Publishing → Add a pending publisher** with:
   - Project name: `modeldock-control`
   - Owner and repository: your GitHub owner and repo
   - Workflow: `release.yml`
   - Environment: `pypi`

## Each release

1. **Check the quality gate passes locally:**

   ```bash
   ruff check . && ruff format --check .
   mypy
   pytest
   cd frontend && npm ci && npm run typecheck && npm test && npm run build && cd ..
   python -m build && twine check dist/*
   ```

2. **Set the version** in `src/modeldock/_version.py`, following
   [semantic versioning](https://semver.org/):
   - patch (`1.0.1`) for fixes,
   - minor (`1.1.0`) for backwards-compatible features,
   - major (`2.0.0`) for breaking changes to the documented SDK or API.

3. **Update `CHANGELOG.md`.** Move items from *Unreleased* under the new version and date.

4. **Commit and tag:**

   ```bash
   git commit -am "Release 1.0.1"
   git tag v1.0.1
   git push origin main v1.0.1
   ```

5. The `release.yml` workflow builds the frontend, builds the wheel and sdist, runs the checks,
   and publishes to PyPI.

6. **Verify** in a clean environment:

   ```bash
   python -m venv /tmp/verify && /tmp/verify/bin/pip install modeldock-control==1.0.1
   /tmp/verify/bin/python -m modeldock --version
   ```

## Important

- A version published to PyPI **can never be replaced**, only yanked. If a release is broken,
  publish a new patch version.
- The wheel must contain `modeldock/web/dist/index.html`. `scripts/` contains a release check
  that fails the build if the dashboard is missing.
