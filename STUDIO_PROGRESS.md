# Studio 1.7.0 work log

Local branch codex/studio-1.7 starts at aeae817 (1.6.1). No production push, deployment or permission changes authorized. Only use a disposable local bare repository for push tests.

- Investigation complete. 23 tracks, 22 references, two albums. The existing private Tk draft validates with matching catalog and 12 saved cue sets. Keep it and all original assets untouched.
- Shared settings, isolated draft jobs, local browser controller, UI, release automation, verification and guide implemented.
- Preserve the v1.6.1 AutomaticLyrics, pitch review and real mic paths. Use a separate .cache/studio workspace, no admin code in dist. Check Git status and this log before resuming.
- Shared schema, build validation and public player integration implemented. Initial npm test (9) and production build passed.
- Studio draft storage, browser UI, loopback controller and candidate release gating added. The two-song private ZIP rehearsal passed with 21/21 and 58/61 anchored lines. Browser and Git verification completed below.

## Local checkpoint · 2026-12-25

- Launch with `studio.cmd`, `./studio.sh` or `python -m scripts.studio`. [Administration](docs/studio.md) and [48 settings](docs/studio-settings.md). Python entry point started on loopback and returned v1.7.0, 23 tracks and no draft changes. The new initial head in ignored .cache/studio is independent of .cache/album-manager.
- Production bundle built successfully with existing Lucide directive warnings. All 69 catalog assets matched source bytes. Against aeae817 the only public input changes are site.json and version.json. No admin files in dist. Existing Tk draft still validates. No real remote, deployment or repository settings changed.
- Final npm test 9/9, Python discovery 42/42, npm run build passed and npm run test:ui 23/23. The 440 Hz trace test initially missed one frame with three workers. Two isolated repeats passed. Playwright now uses two workers to reduce contention for time-sensitive browser audio. Test thresholds are unchanged.
- Browser checks include Studio desktop English dark mode, Hebrew RTL light mode at 360 px, color preview, gate and tolerance edits, JSON export/import, artist rename, SVG upload, duplicate rejection, invalid-title recovery, undo/redo and cross-origin POST rejection. Screenshots are local only under .cache/studio-desktop.png and .cache/studio-mobile.png.
- The separate temporary ZIP rehearsal used one English and one Hebrew pair from this checkout. Both validated. Voiced coverage was 44.9% and 30.8%. Anchored rows were 21/21 and 58/61. This is coverage, not a new timing accuracy benchmark. The unchanged v1.6.1 timing and pitch caches were reused where available.
- Two isolated Git rehearsals pushed only to disposable file-based bare remotes. The final rehearsal verified the remote HEAD, a clean checkout, changed settings and featured placement, unchanged song files and restoration of the prior catalog and configuration into a draft. No branch merge or tag. Keep this branch local pending approval.

## Next checks

Run the commands in docs/studio.md from the prepared checkout. Do not repeat full-catalog inference. After explicit owner approval, review the private branch for integration and verify HTTPS markers against the actual Render site. Real deployment, provider failures, Linux launch, physical microphone, mobile hardware, native sharing and cross-browser tests remain unverified. Monitor uses public onrender.com markers only. Specialized manual word editing remains in Tk. Studio does not migrate private Tk drafts, edit every interface string, replace installed app icons or provide a freeform layout editor. Processing cancellation takes effect between songs. See the recovery section for limitations of multi-file Git operations.
