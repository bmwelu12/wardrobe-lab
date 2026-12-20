# Changelog

Analyzer versions are recorded here whenever an analyzer's output changes for the same input (AGENTS.md, rule 5).

## 0.1.0 — M1: skeleton and design system

- Backend: FastAPI app factory, `/api/health`, `/api/statement-kinds`; settings refuse any non-loopback host.
- Frontend: Vite + React + TypeScript + Tailwind + D3; design tokens; bundled fonts; primitives (Masthead, Nav, Rule, SectionHeading, Figure, DataTable, Finding, Footnote, StatementMarker, SpecimenPlate, Button, TextInput); D3 figures (PaletteStrip, StripPlot, Annotation); style sheet page at `/style`.
- API types generated from the OpenAPI schema (`make gen-api`).
- Design: `taupe` darkened from `#8C7B6B` to `#6E6054`. The original failed WCAG AA for text (3.6 : 1 on ivory); a token contrast test now guards every text pairing.
- No analyzers yet.
