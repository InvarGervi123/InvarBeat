# Contributing

Use the development and test instructions in README.md. Keep changes focused on one behavior per commit. Create a branch, write English commit messages and explain behavioral changes and test coverage in the pull request.

- Keep the runtime browser-only. Never add credentials, uploads, remote inference or synthetic scoring paths.
- Update English and Hebrew together. Check narrow screens, direction, touch targets, keyboard focus and both themes.
- Document public contracts in JSDoc or Python docstrings. Explain units, timing assumptions and failure behavior. Keep ARCHITECTURE.md and PROJECT_STATE.md current.
- Add deterministic fixtures for scoring and import changes. Separate test-device audio from actual hardware observations.
- Only the maintainer publishes releases or adds album content. Do not submit music, transcriptions, generated references, cache contents or model weights without explicit rights and maintainer approval.
- By contributing software you agree to license it under Apache License 2.0. Retain required third-party notices. Report security-sensitive issues privately to the maintainer.

Before review run npm test, python -m unittest discover -s tests, npm run build and npm run test:ui. Never push a public mirror of the album-bearing Git history.
