# Architecture

The system uses a small, standard-library-first pipeline:

1. `skill_source_harvester` downloads curated open-source playlists and merges official fallback candidates.
2. `skill_stream_validator` validates HLS manifests concurrently and rejects non-HLS, blocked, or timed-out streams.
3. `skill_m3u_builder` applies smart Turkish name matching, ranks candidates, and emits a stable 17-channel M3U.
4. GitHub Actions runs every six hours and commits only when `tr_ulusal.m3u` changes.

No credentials, DRM bypass, proxy evasion, or user-content scraping is used. Candidate domains are restricted to public broadcasters and reviewed open-source repositories.
