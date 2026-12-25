# InvarBeat Studio 1.7

[מדריך ניהול למתחילים בעברית](studio-he.md)

Studio is an owner tool for the private checkout. It runs Python only on the maintainer's machine. Keep the repository, archives, local session URL and backups private. Only the maintainer imports or releases content. Confirm distribution rights before publishing. Anyone with a public asset URL may be able to download it even when a row or download button is hidden.

## Install and start

Use a writable private Git checkout, Node 24 with npm, Python 3.11–3.13 with venv, Git and Chrome. Run from the repository root. Playing and deploying the built site require no Python. The Studio browser test uses Python from PATH, or set PYTHON to the virtual environment interpreter.

```sh
npm ci
python -m venv .venv
```

On Windows run `.venv\Scripts\python.exe -m pip install -r scripts/requirements.txt`, then double-click `studio.cmd`. On Linux use `python3` if needed, run `.venv/bin/python -m pip install -r scripts/requirements.txt`, then `./studio.sh`. Both launchers prefer the checkout venv. If your existing Python already has the audio dependencies, use it directly with `python -m scripts.studio`. A new empty venv will not see models' Python dependencies installed in another environment.

Studio builds the site on first run or a version change. Rebuild with `npm run build` after same-version code changes. Keep the terminal open. Open its private loopback URL if the browser does not start. Use `--no-browser` for manual launch. Stop with Ctrl+C after jobs finish. Do not forward ports, bind to a LAN or serve the repository root. Use one Studio session at a time. The admin page and preview run on separate random ports. Browser preferences can reset across launches.

For full automatic timing, install `python -m pip install torch transformers safetensors` in that same environment and prepare the [two local snapshots](../README.md#automatic-lyric-timing). Check **Overview** for missing dependencies. Pitch preparation works without lyric models. No model or API token belongs in the repo. For Chromium instead of Chrome install `npx playwright install chromium` and set CHROME_CHANNEL to chromium.

**התחלה מהירה** · הפעילו את `studio.cmd` או `./studio.sh`, עברו לעברית ובחרו אלבומים או ייבוא. הוסיפו הקלטת מקור, פלייבק ומילים, בדקו את הדוח והאזינו בתצוגה המקדימה. השינויים נשמרים בטיוטה מקומית. צרו גיבוי לפני שינויים גדולים. פרסום דורש אימות, בדיקות, ענף main נקי ואישור מפורש. אין לחשוף את כתובת הניהול.

## Everyday workflow

1. **Overview** shows the release, track and album counts, environment and differences. Switch Studio direction and theme in the sidebar. On small screens scroll the navigation horizontally. Website theme and language are separate.
2. **Albums** creates collections with independent artist credits. Create a new album explicitly, then upload its cover. Removing an album moves tracks to Singles. Use ↑ and ↓ to move albums and songs in their respective lists. Songs appear in catalog order within each collection.
3. **Import** accepts a ZIP, folder or multiple individual files from a picker or drop zone. Select an album or Singles and a fallback artist. Use `Artist - Title.mp3`, `Title instrumental.mp3` and `Title.txt`. The markers קריוקי, פלייבק and karaoke also work. Supply UTF-8 text with one line per cue or TSV with start seconds, end seconds and lyric text. Timing is relative to the instrumental. Matching ignores punctuation and case and retains legacy title aliases. Submit both versions together. For a later second file use the existing song’s audio buttons. One batch targets one collection. Folder hierarchy is ignored.
4. The first eligible cover fills an empty album cover. Use PNG, JPEG, WebP or a static SVG consisting of permitted shapes, gradients and text. Audio can be MP3, WAV, OGG or FLAC. Prefer MP3 for portability. Studio stages the original bytes and preserves the download name. The upload limit is 100 MB per asset and 512 MB per ZIP or expanded batch, with up to 500 eligible ZIP entries. Use trusted sources. Existing recording digests are skipped, duplicate roles are rejected, and unpaired tracks default to listen-only. Review skipped names and ambiguous titles.
5. **Songs** edits titles, credits, categories, album, visibility, featured status, song cover, mixes and lyrics. Search includes categories. Featured songs appear before ordinary playable tracks on Home. Removing a row can remove its unshared public media at publication. Original archives remain separate. Hidden rows stay in the public manifest. Listen-only removes the playable link and parks the guide for reuse in this workspace. Changing audio invalidates timing and keeps the words. Review before confirming.
6. Existing single-item and site fields autosave after a short pause. Wait for **Draft saved**. Use the checkboxes for multi-selection, then **Apply to selection** to change shared fields or edit each selected lyric separately. Blank bulk metadata fields keep existing values. Apply before changing selection. **Artists** lists exact credits and can rename matching track or album credits independently. A new credit creates a new directory entry. Artist biographies and profiles are outside the catalog model.
7. **Audio processing** operates on checked songs. Automatic import processes new pairs by default. The standard preset runs three-window alignment, vocal isolation, Praat pitch extraction and Pitchy review as needed. It reuses existing guides and the v1.6.1 acoustic caches. It uses supplied untimed Hebrew and English text for line and word synchronization. It does not invent missing lyrics. **Guide only** needs no lyric model. **Strict** flags minimum correlation below 0.30 or voiced coverage below 5 percent after guide preparation. Treat this flag as a listening review, not a permanent block on publishing. The mandatory pairing checks remain in force.
8. Reports show the weakest correlation, signed offset, voiced pitch coverage and contiguous unvoiced gaps over the chosen threshold. These can include missed vocals. Audition both mixes, repeated lyrics and overlaps. Existing fully timed rows are left alone. For mixed or corrected rows, complete the TSV manually or confirm **Replace timings** to realign the whole song. The legacy Tk tool still offers specialized manual word review. Its drafts and private Lyrics Sync workspaces are independent. Studio starts from the released catalog and never silently imports private Tk edits.
9. **Site settings** supports search by either language or key. Toggle **Advanced** for all controls. Select a song to override volume, tolerance or attack. Reset returns to the inherited value. **Export JSON** saves settings only. Import checks the version, types, ranges, song IDs and referenced art. Use a backup to carry media. See the [settings reference](studio-settings.md).
10. Enable **Live preview** to refresh a second view after saved settings changes. **Preview** loads the draft over the built static player. Toggle mobile width or open the separate window for full playback and mic testing. Preview omits incomplete cue lists. Local preferences and corrections may mask changed defaults. Use a new browser profile or a restarted session for a clean check. Reopen Preview to refresh a previously opened window.

## Validate and publish

**Validate draft** checks metadata, asset availability, audio digests, audio pairing, reference lengths, lyric and word boundaries and configuration. Correct the named item and retry or undo. An unverified pair must be fixed or explicitly set to listen-only. Check the change summary. Choose a higher numeric version and edit the suggested one-line changelog. Additions suggest a minor release, other edits a patch.

**Test & build** only creates a local candidate. It runs Node tests, the Studio Python suite including full candidate catalog validation, the production build and a Chrome smoke test at desktop and mobile widths. It reports the largest touched file and Git object totals. The complete historical album and interface tests assume specific content and labels. Use the full repository checks for software releases and review any content-specific fixtures when changing those assumptions.

Only **Commit & push** can publish. It requires a clean main branch and the exact phrase shown for the chosen version. The branch must match origin/main after fetch. The action repeats checks, backs up the draft and previous release, writes the release inputs and metadata, commits the enumerated paths and pushes main using existing Git authentication. Other branches can rehearse locally. No visibility, provider, credential or permission changes are made. Never confirm a prompt for an unreviewed release. A connected Render Static Site can auto-deploy on push.

After a push use **Monitor current version** with the public hostname ending in `.onrender.com`. This optional HTTPS check compares version.json, the release HTML marker and the homepage marker for up to 30 attempts with ten-second intervals. It does not access Render credentials, build logs or a provider API. If verification expires, check provider logs and edge caching before retrying. Test a real microphone, deep links and downloads on the deployed site.

## Recovery and maintenance

- Use **Undo** and **Redo** for the last 60 private steps across sessions. Processing can create more than one step per song. A new edit clears redo. A stale browser tab must reload before writing. Invalid settings never advance the saved revision.
- **Stop after step** requests cancellation between songs. Model inference already running finishes first. **Retry unfinished songs** uses the saved queue after interruption or failure. A new batch supersedes the queue. Recheck selected songs after undo. Validation, import, backups, builds and commit operations should finish uninterrupted.
- Create a **Recovery** snapshot before major edits. Copy the complete backup directory to private offline storage. Backups include staged and linked media, configuration and timing state. They exclude caches, source code, the Git repository and secrets. Keep the original archives independently. Old revisions, uploads abandoned mid-transfer, local logs and backups consume disk space. Archive the entire workspace before manual cleanup.
- Restore a snapshot into the local draft, check differences and validate. For a published rollback use the pre-release snapshot identified by the job, then release a higher patch. This restores site content and settings. Revert software changes separately through Git. Never reset or force-push shared history.
- If the checkout changed under a draft, stop Studio, copy `.cache/studio` privately and move `head.json` outside that directory to start from the current release. Restore a known snapshot. Preserve the archived state for manual reconciliation. Local JSON revisions use atomic replacement. A machine failure during multi-file publication can still require manual Git recovery. Inspect status, the last commit and backups before retrying.
- A failed build leaves the checkout untouched. A failed Git push leaves a local commit. Check divergence and authentication, then use `git push origin main` only after approval. Restart Studio after a branch change. See `.cache/studio/events.jsonl` for job stages. Technical errors can include English library diagnostics.
- The Studio UI is bilingual. Settings cover selected public copy, theme tokens, layout, player and scoring controls. The site retains its existing component structure, bundled fonts, installed icons, fixed analysis clock, WAV format and microphone-only gameplay. It has no arbitrary page builder, executable extensions, translation editor for every dialog or cloud administration service.

## Rehearsal commands

Run from the repository root with the audio environment active. Use `$env:PYTHONPATH=(Get-Location).Path` in PowerShell or `export PYTHONPATH="$PWD"` on Linux before the two standalone Python rehearsals. The album rehearsal needs the private catalog and local alignment snapshots. It stages a temporary two-song ZIP from the supplied originals and may populate ignored acoustic caches. The publication rehearsal creates an independent temporary repository and local bare remote and verifies draft rollback. Neither uses the production origin.

```sh
npm test
python -m unittest discover -s tests
npm run build
npm run test:ui
python tests/studio-album.py
python tests/studio-publish.py
```
