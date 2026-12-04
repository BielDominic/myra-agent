# Historical phase documents

The single source of truth for overall MYRA progress, current priorities and phase checklists is the root [ROADMAP.md](../../ROADMAP.md). Do not maintain a competing progress percentage or a separate overall roadmap in this folder.

## Current active work (2026-12-04)

- **Phase 35 — Universal file access and per-action approval:** active priority. Read/list now covers the workspace, current user profile and local fixed/removable drives, while blocking Windows system areas, credential folders, other profiles and UNC shares. `list_drives` exposes local drive discovery to the planner. File mutations pause for desktop approval; a persistent metadata-only JSONL audit is implemented. File metadata and bounded content search are implemented. Automated tests cover symlink/junction blocking, concurrency and simulated failure recovery; physical removable-drive and manual installed end-to-end acceptance remain open. See the root roadmap for the full checklist.
- **Phase 36 — GitHub MCP integration into MYRA:** near-term planned work. Integrate it as an internal MYRA component, not as a separate product or experience.

## Historical phase specifications

The remaining documents in this folder preserve implementation notes and validation evidence for earlier phases. Their historical status is not automatically the current project status; consult the root roadmap before changing phase completion labels.