# Desktop Steam implementation plan

**Goal:** Display honest Continue? card data in desktop Steam without changing Big Picture.

**Architecture:** Append a separately disposable DOM adapter to the existing bundle. Discover Steam classes through the existing webpack bootstrap; bind only explicitly desktop windows. Reuse backend card display policy, SFW and empty-state helpers, media selection and trimming, settings/language notifications. Keep Steam artwork and actions as the fallback.

**Tech stack:** Existing Python backend, vanilla DOM JavaScript, offline Chromium Playwright fixtures. No dependencies.

## Alternatives and decisions

- Chosen: scoped DOM additions below the native logo, independent of React reconciliation. This keeps the existing BP render path intact and makes restoration explicit.
- Rejected: reusing the full BP panel, because its viewport sizing and media/music effects target gamepad UI.
- Rejected: copying the private desktop prototype, because its data sources and page redesign exceed the brief. Read-only inspection is limited to class/window/anchor/store shapes and logo handling.
- Disk metadata is display only. No new click action or Steam API mutation.

## Steps

1. Add failing desktop tests with synthetic cards and Steam class/store fixtures; preserve their initial output outside the worktree.
2. Add `pc/desktop_page.js`, bootstrap discovery export, bundle hashing/packaging. Exercise desktop gating, lifecycle and route cleanup.
3. Implement hero, honest facts/empty states, SFW suppression, video policy/playback lifecycle, native play label and HLTB/disk metadata.
4. Add persisted boolean settings and seven-language strings/UI; verify immediate cleanup and refresh.
5. Add EN/RU/UK README paragraphs and Unreleased changelog. Inspect fixture screenshots for resume and empty cards.
6. Compare BP fixture DOM against a bundle assembled from baseline 9dcf84f sources; run targeted verification and full local CI with explicit basetemp and disabled pytest cache.
7. Independently review final diff, fix material issues, repeat affected checks. Make exactly one local commit. Record raw outputs, screenshots, self-critique and commit stat in the designated attempt report.

## Verification boundaries

No live Steam, games, real saves, uploads, tags or publication. All browser traffic is intercepted by fixtures; backend settings tests use temporary directories. Fixture success does not establish compatibility with every Steam update; conductor owns live validation.
