# DisinfoRadar UI/UX improvement plan

## Goal

Make the next investigation step obvious and keep evidence, reports and data in focused screens. Preserve the existing collection, causal analysis, Gemini/OpenAI, immutable evidence, review and recovery workflows.

## What needs fixing

The previous selected-investigation page measured about 4,100 pixels high with 32 visible buttons. On a 390-pixel mobile viewport, the investigation began around 1,436 pixels down. Creation forms and settings preceded the work, navigation only scrolled, and AI/report actions appeared after long technical details. Repeated demonstration cases crowded the sidebar.

## Approach and sequence

1. **Map the current workflow.** Identify controls and state that must survive: collection, historical cutoff, pagination, drafts, background jobs, saved reports, settings and exports.
2. **Rebuild the application shell.** Use compact navigation, a grouped/searchable investigation picker, one selected-investigation header, and four real views: Overview, Evidence, Reports and Data. Give Settings a separate screen. Use a two-step new-investigation dialog rather than a permanent setup form.
3. **Guide the next action.** Overview summarizes the source and inspection window and offers a contextual next step. Creating a case opens Data; creating a report opens Reports. Reusing the guided example avoids creating duplicate demonstration cases.
4. **Focus the report experience.** Use a report list and focused detail area. Place AI analysis, printable report and export actions at the start. Keep provenance, model coverage and execution details collapsed. Preserve citation navigation and review drafts.
5. **Verify the complete experience.** Check keyboard navigation, dialog validation/Escape/focus, deep links, separate settings, source creation/import, background work, historical inspection, report creation, Gemini workflow, saved reviews and exports. Check desktop and 390-pixel layouts and confirm no browser errors or horizontal overflow.
6. **Package the result.** Update the usage guide, record verification and screenshots, run core regression tests, and build a release containing the new interface without runtime credentials or data.

## Design decisions

- Keep the existing navy/teal visual identity, with a quieter canvas and clearer type hierarchy.
- Show one task screen at a time; retain the selected case when visiting Settings.
- Group demonstration cases without deleting or archiving any stored evidence.
- Keep operational status visible and advanced research detail available on demand.
- Preserve existing backend APIs and inference semantics. UI polish does not establish detection accuracy or campaign intent.

## Acceptance checks

- The selected investigation and its next action appear in the initial mobile viewport.
- Overview, Evidence, Reports, Data and Settings work independently with a clear active navigation state.
- Creating an investigation requires a valid source and name and lands in the relevant collection controls.
- Creating/opening a report moves directly to its view; its main actions precede the evidence appendix.
- Citations, reviews and background refresh retain the correct investigation and analytical cutoff.
- Keyboard users can open/close the dialog and return to the initiating control.
- Existing observations, frozen reports and API keys retain their established persistence and privacy behavior.

## Progress

- [x] Workflow and clutter audit
- [x] Application shell and responsive layout
- [x] View routing, guided setup and contextual actions
- [x] Report workflow and sidebar organization
- [x] Browser and backend regression verification
- [x] Updated handoff and release package

## Implemented result and evidence

Release **0.7.0** implements the six steps above. Main text and report prose use 16px type; supporting text is generally 14px, compact metadata 12px. Main mobile controls have 44px targets. The mobile investigation picker starts collapsed and contains its own guided-example action when expanded.

The final synthetic-example measurements are recorded in [UI_UX_VERIFICATION.json](UI_UX_VERIFICATION.json):

| Measure | Previous interface audit | Redesigned interface |
| --- | --- | --- |
| Desktop page height | About 4,100px | Overview: 1,272px at 1440px width |
| Mobile page height | About 6,366px | Overview: 1,987px at 390px width |
| Selected investigation begins on mobile | About 1,436px | 347px |
| Mobile next-step button | Below the setup and long investigation page | Fully visible by 747px in an 844px viewport |
| Displayed buttons in audited desktop view | 32 | 19 |

These are representative layout measurements, not an independent usability study. Other task screens have their own content lengths.

Verification passed **27 browser checks**, **236 backend tests**, and **29 clean installed-wheel checks**. Browser checks use an isolated temporary workspace and fixture provider/source responses, exercising the actual jobs, storage, validation and reports without sending new live requests. Delayed responses cannot replace a newer case or screen, report and candidate drafts survive screen changes, and background polling preserves report/job keyboard focus. Arabic report prose renders right-to-left. Desktop and mobile checks reported no JavaScript errors or document overflow.

The [README](../README.md) and [demo guide](../HACKATHON_DEMO.md) explain the new flow. The release archive is `artifacts/release/DisinfoRadar-0.7.0.zip`; the wheel is `artifacts/dist/disinforadar-0.7.0-py3-none-any.whl`. Synthetic screenshots are under `artifacts/verification/ui-0.7.0/`. The older fallback video is explicitly labeled as the previous interface.

## Next feedback cycle

Observe first-time users creating a case, importing data and reviewing a cited report. Record task completion, wrong turns and terminology questions, then prioritize demonstrated problems. A refreshed presentation video can show the new views. Independent campaign accuracy, Arabic-quality assessment and public-pilot operations remain separate research and deployment work.
