# Maintainer guidance

Read PROJECT_STATE.md and ARCHITECTURE.md before editing. Preserve source archives and original recording bytes. Never commit caches, credentials or model weights. Keep this repository private while it contains album data. Only the maintainer adds songs or publishes releases.

Keep runtime code static, local and bilingual. Use actual microphone observations exclusively during production play. Browser test devices and generated signals belong only in tests. Document public contracts with JSDoc or Python docstrings. Update both language strings, docs and tests when changing behavior.

Run npm test, python -m unittest discover -s tests, npm run build and npm run test:ui before release. Check file sizes and Git object totals before audio commits. Use small reversible English commits. Review README.md for import, licensing and deployment details.
