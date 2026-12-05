# WAMS project deliverables

Everything the WAMS project sheet asks for, in one place. Styled with the DriveFix app design system (Plus Jakarta Sans, Newsreader italic, Space Grotesk, navy and orange).

| # | Deliverable | File |
|---|---|---|
| 1 | Project descriptor | `01-project-descriptor.md` |
| 2 | Technical report | `02-technical-report.md` |
| 3 | Presentation (16 slides, speaker notes inside each file) | `03-presentation/` |
| 4 | Interactive multi-server proof | `04-multi-server-proof/index.html` |
| - | Screenshots and saved output from the real runs | `evidence/` |

## Who runs what on project day

See [`START_HERE.md`](../../START_HERE.md) at the root of the repository: roles, the exact commands per machine, the rules and troubleshooting.

## Notes

- The presentation is stored as source: `deck.json`, `deck.css`, `slides/*.html`, `assets/*.svg`. The finished deck lives in Claude's Slides editor, where it exports to PowerPoint or PDF.
- The proof page is one HTML file. Open it in a browser, run `tools/proof/multi_server_proof.py --consul http://<platform-ip>:8500 --gateway http://<platform-ip>:8080 --out proof.md --json proof.json`, then paste `proof.json` into the page.
- Team (cover slide, descriptor, report): Ahmed Chafie Sifi, Mohamed Abdelhak, Abderzzak Lamari, Soumia Guerd, Aicha Loubar, Kenza Bentarzi.
- Still to fill before the session: `[name]` on the multi-server slide, one per PC (who runs which service).
- The multi-machine run has not happened yet. Both documents and the deck say so. Add the collector output after the real run.
