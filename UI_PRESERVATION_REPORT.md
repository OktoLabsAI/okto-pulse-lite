# R5 UI preservation

The R5 branch starts at the pinned Community commit
`d2bfa4d235dfc4e522fcb94588fe9640c2795cad`. The frontend source census
checks the Git blob of each scanned module. It records imports, exported
symbols, component areas, and candidate REST call sites. See
[ui_components.csv](inventory/ui_components.csv) and
[frontend_api_calls.csv](inventory/frontend_api_calls.csv).

The Git tree contains all 844 PNGs referenced by the 128 screenshot links in
this report. The screenshot index records each image's SHA-256 and
dimensions. The inventory verifier checks both against the actual files.
[Screenshot index](inventory/ui-screenshot-artifacts.json).

The baseline passed `npm ci` and `npm run build` with Node 24.15.0. Vite
produced 78 contract-listed assets. The packaged tree checksum reported by the
upstream build was
`ed7f461e00aff7b4fd68d1bb81080c7e359b51daae4ca0dc5de7062c650c723e`.

[The R5 preservation spec](frontend/tests/visual/r5-preservation.spec.ts)
captures the original five stages, header menu, Board settings, Guidelines,
Design System, Knowledge Graph, Analytics, Help and About at 1440 × 1000 and
390 × 844. The viewport images are in
[`output/playwright/r5-baseline`](output/playwright/r5-baseline). The browser
runs against a disposable baseline installation seeded by the original CLI.
The settings capture covers the entry panel. Entity detail states, canvas
interactions, theme coverage and per-view visual comparisons remain pending.

Baseline Vitest measured 3,102 passed and 3 failed tests across 305 test files.
The failures were in `HelpPanel.resourceGate.test.tsx` and two foreign Spec
context cases in `CardModal.test.tsx`. The paired rerun completed 3,105
passing tests on the tag and 3,111 on R5, with two workers per run and
a 15-second test timeout. All 305 tag Vitest files ran on R5.
[Paired Vitest results](inventory/r5-frontend-v043-paired-results.json).

The upstream browser run against the
disposable server with the freshly built bundle measured 8 passed, 26 failed, 2 skipped and
1 that did not run. This run included the upstream graph, historical archive,
onboarding, lineage and delivery suites. The R5 preservation spec passed all
16 desktop and mobile cases against the exact tagged bundle.

The pristine tagged bundle and the exact R5 transplant returned identical
HTML. The freshly rebuilt bundle generated a different HTML asset reference.
The exact transplant check compares the shipped bundle from the tag.
[Runtime evidence](inventory/transplant-runtime-comparison.json).

The paired installed Chromium test opened the original Project Structure,
Research decisions and Spec Decisions panels after restarting both runtimes.
The structure view showed the linked Task and Code Evidence. The decision
views showed the persisted predecessor, rationale and alternatives.
The baseline UI inventory links seven declarations to the three tagged
captures. The capture index verifies the original PNG digests.
[Paired captures](docs/CODE_INTELLIGENCE_PRESERVATION.md) and
[tagged UI bindings](inventory/ui-baseline-captures.json).

The installed Chromium test verified separate recorded percentages and
denominators alongside the existing Delivery views. It checked the reason
on the unassigned Spec criterion and the scenario with no recorded result.
The Test Card rendered the zero implementation denominator as Unknown.
[Spec](output/playwright/r5-scope-progress/installed-spec-progress.png),
[Task](output/playwright/r5-scope-progress/installed-task-progress.png),
[Test](output/playwright/r5-scope-progress/installed-test-progress.png).

On the updated wheel, Chromium opened Recorded scope progress in Delivery
Intelligence. The dashboard requested the aggregate when opened and the
Spec row exposed the failed scenario. The same failure and the Card revision
were visible in the original Bug Delivery tab.
[Board](output/playwright/r5-board-scope-progress/installed-board-progress.png),
[Bug](output/playwright/r5-board-scope-progress/installed-bug-progress.png).

Chromium opened Resource Gate in the original Ideation and Refinement
Resources tabs and verified the missing Architecture and Mockup rows. In
the Spec modal, the disabled In Progress action now describes the backend
validation blocker. Board Config showed the persisted policy for both boards,
and Bug Delivery showed the configured difference for identical progress.
[Ideation](output/playwright/r5-gate-policy/ideation-resource-gate.png),
[Refinement](output/playwright/r5-gate-policy/refinement-resource-gate.png),
[Spec before](output/playwright/r5-gate-policy/spec-validation-before.png),
[Spec after](output/playwright/r5-gate-policy/spec-validation-gate.png),
[Blocking Bug](output/playwright/r5-gate-policy/bug-delivery-blocking.png),
[Advisory Bug](output/playwright/r5-gate-policy/bug-delivery-advisory.png).

Chromium checked the five Requirement Lint options in Board Config on the
pinned Community build and the installed Lite wheel. Both
reopened with Portuguese and German selected, then saved German on its own.
[Community captures](output/playwright/r5-lint-languages/baseline) and
[Lite captures](output/playwright/r5-lint-languages/lite).

The shipped baseline and the installed Lite wheel showed the same rendered
Markdown and resource revision in the Spec and Card Knowledge Workspace.
Chromium uploaded and downloaded the same Card attachment and reopened its
original Resources tab after restart.
[Baseline Knowledge and attachment panels](output/playwright/r5-knowledge-resources/baseline),
[Lite Knowledge and attachment panels](output/playwright/r5-knowledge-resources/lite).

The paired entity detail run opened an authored Knowledge item from Ideation
Resources and a saved HTML preview from Story Mockups at 1365 × 900 and 390 × 844.
The rendered content and controls stayed available in both layouts. The Lite
Ideation header includes the Evaluating action authorized by M03. The first
Board activation request on the tagged server returned 503. The resource panels
and previews still loaded through their native endpoints.
[Tagged entity detail captures](output/playwright/r5-entity-detail-resources/baseline)
and [Lite entity detail captures](output/playwright/r5-entity-detail-resources/lite).

The pinned inventory binds the Story modal to the 390 px Mockups capture
and the Ideation modal and Knowledge tab to the 1365 px Resources capture.
The four retained pairs were compared pixel by pixel. The Story desktop
and mobile differences occupy the lower 122 and 116 pixels respectively.
The Ideation pairs include the Evaluating action, disposable resource IDs
and differences in background queue state. The rendered previews and
the original modal controls are visible on both editions.
[Capture bindings](inventory/ui-baseline-captures.json) and
[paired pixel measurements](inventory/r5-knowledge-resources-verification.json).

The first R02 candidate passed the same 16 desktop and mobile cases.
[Candidate captures](output/playwright/r5-candidate) and the
[pixel measurements](inventory/visual-comparison.json) compare 28 viewport
pairs. These measurements include differences from separate disposable boards
and transient UI states. Eighteen pairs are pixel-identical. The reviewer
policy captures show the approved control change below the first fold. The
visual checks cover the named screens and entry
panels. Entity detail, canvas, theme and interaction coverage remain pending.

The [lineage browser test](frontend/tests/e2e/lineage-without-sprints.spec.ts)
passed against the tagged baseline and the R5 bundle after aligning its mock
with the preservation harness. The fixture acknowledges the read-only
workspace revision query and one initial board runtime activation. Opening
the lineage graph and the connected Task detail produced no additional
writes.

All 26 focused frontend tests for the lineage modal and its API client passed
on R5. They cover the dependency overlay, branch lanes, Bug regression edges
and directional routing. The packaged browser test verifies opening a linked
Task detail.

The [native lineage browser test](frontend/tests/e2e/installed-lineage.spec.ts)
exercises the shipped React Flow modal against fresh SQLite stores on the tag
and the installed wheel. It verifies both modes, every arrow in a branching and
merging precedence graph, cross-Spec Task/Test dependencies, the linked Bug
detail, source paths, minimap, status, zoom, pan, fullscreen and keyboard focus
restoration. A separate fixture produces HTTP 409 and a recoverable cycle
warning. The browser flow leaves the five graph source tables unchanged.
The 430 px fullscreen capture shows the header overlap and clipped right edge
in both builds from that run. Desktop fullscreen is pixel-identical. The largest
unmasked difference across the five paired captures is 0.1071%.
[Native lineage evidence](inventory/r5-a1-lineage-verification.json).
[Baseline captures](output/playwright/r5-native-lineage-baseline).
[Lite captures](output/playwright/r5-native-lineage-lite).

In both v0.4.3 Community and the earlier R5 wheel, opening lineage from a nested
Spec placed the detail's backdrop over the graph. The corrected wheel opens the
same graph above its source detail, preserves the selected node while its detail
is open, and restores keyboard focus when the graph closes. The paired desktop
captures include the original covered dialog and the reachable Task after the
correction. The trace follows the retained Story, Ideation, Refinement, Spec,
prerequisite and Task links through their original detail surfaces.
[Cross-reference captures](output/playwright/r5-cross-reference).

The [native Design System and mockup test](frontend/tests/e2e/installed-design-resources.spec.ts)
traverses the header catalog and Spec Resources on both installed builds.
The populated Design System panel is pixel-identical. The desktop and
430 px mockup previews differ by 1,457 pixels each, all within the
generated Design System UUID in the badge. The Lite editor also
round-trips prose and structured tokens in one payload.
[Design System and mockup evidence](inventory/r5-a1-design-resources-verification.json).
[Baseline captures](output/playwright/r5-native-design-baseline).
[Lite captures](output/playwright/r5-native-design-lite).

The mockup ancestry browser case opens the Refinement editor and the
derived Card on the exact tag and installed wheel. The Lite Card retained
its copied preview after the source Spec changed. The Card Resources panel
exposed the preview and no add or delete control. Captures cover the
Refinement editor and the Card Resources panel at desktop and 430 px.
[Mockup ancestry evidence](inventory/r5-a1-mockup-ancestry-verification.json).
[Baseline captures](output/playwright/r5-mockup-ancestry-baseline).
[Lite captures](output/playwright/r5-mockup-ancestry-lite).

The paired run on the pinned server and the installed Lite listener passed
18 Playwright cases on each server. It covers keyboard theme switching and
persistence across reload at desktop and mobile widths. Twenty-seven of
32 captures are pixel-identical. The two reviewer-policy captures show the
approved control changes. Three other captures differ in the Tasks, Knowledge
Graph and Design System views. The pair runner uses fresh data homes and
waits for the Analytics funnel before capture.
[Baseline captures](output/playwright/r5-public-baseline-ready).
[Lite captures](output/playwright/r5-public-candidate-ready).
[Pixel measurements](inventory/visual-comparison-public.json).

The focused Analytics runs passed 111 frontend tests and 42 backend tests.
They cover panel routing, coverage, delivery, Board dashboards, flow-health
surfaces and the SQLite API contracts. The later populated comparison
exercised the overview period, title search, Spec and Bug drilldown,
Ideation and Refinement detail, coverage obligations and Delivery
Intelligence filters. Both runtimes passed the two Chromium cases. The
Lite capture also shows current criterion and scenario progress and the
failed Bug scenario. The focused Analytics rerun passed 160 frontend and
89 backend tests.
[Tagged captures](output/playwright/r5-analytics-preservation/baseline).
[Lite captures](output/playwright/r5-analytics-preservation/lite).
[Paired Analytics verification](inventory/r5-analytics-preservation-verification.json).

The wheel with the updated Help and About passed the same 18 paired
Playwright cases on each server. The test opens Quickstart using the desktop
navigation and the mobile topic selector. It verifies the Lite version label
and license in About. The Header unit tests also check Grafx attribution.
Twenty-six of 32 captures match exactly. The six differences are the desktop
and mobile views of reviewer policy, Help and About.
[Baseline captures](output/playwright/r5-public-baseline-help-verified).
[Lite captures](output/playwright/r5-public-candidate-help-verified).
[Pixel measurements](inventory/visual-comparison-lite-help.json).

The complete Lite Vitest run passed 3,109 tests across 306 files.
[Wheel and frontend verification](inventory/lite-help-wheel-verification.json).

The current tagged and installed comparison covers all five primary tabs and
all 24 Help topics at 1440 × 1000 and 390 × 844. The mobile stage test uses the
original sidebar toggle, scrolls each tab into view and activates it by
keyboard before capturing the loaded panel. The App, stage router and five
panel files have the same Git blobs as the tag. On four mobile captures,
the changed pixels all fall inside the transient graph-update notice and its
shadow. Desktop Tasks differs by one pixel. Populated workflows are covered
by the separate CRUD, Kanban and cross-reference tests.

The desktop Help sidebar and mobile topic selector show the same ordered
topics. Fourteen Markdown topics render the same text. The nine content changes
cover the Lite startup, MCP catalog, optional review, Bug and validation gates,
recorded progress and historical guideline metrics. About retains the original
Okto Pulse name, Grafx attribution and license notices, and adds the Lite edition
and version. Both modals close with Escape. The focused suite also checks that
contextual Help preserves unsaved Board settings. In a separate repeat, the
mobile Specs tab remained partly clipped before scrolling, and the Lite
Knowledge Graph empty state did not load after a Board activation returned
HTTP 503. Those observations remain part of the broader visual and
accessibility audits.
[Installed comparison and captures](inventory/r5-help-about-stage-parity.json).

The Knowledge Graph comparison now prepares the tagged Board with its native
`init` command and waits for the actual graph response in both installations.
Both returned HTTP 200 with an empty graph and rendered the original empty
state at both widths. The first browser read took 10.64 seconds on the initialized
tag and 18.06 and 18.99 seconds in the two cold Lite runs. Those timings came from
disposable runs while the backend suites were active. A separate Lite activation
returned 503 while the graph read succeeded. The raw captures include the
mobile retry notice and the difference in when desktop sidebar counts appeared.
[Knowledge Graph startup and capture evidence](inventory/r5-kg-cold-visual-verification.json).

The local access checkpoint passed 20 browser cases on each server. The
added desktop and mobile cases open Agents from the header, reach the
credential form and open Board Access. The baseline shows the role preset
controls and Lite exposes the key form and binary board assignment.
Capture masks cover the generated Board ID in the two Board Access pairs.
Nineteen of 36 pairs match exactly. The changed pairs include the prior
Help, About and reviewer policy deltas, header menus and agent controls.
Desktop Stories differed by five pixels. Mobile Guidelines captured loading
on Lite and the empty catalog on the baseline. Mobile Knowledge Graph
captures show loading and an error. Both server logs report HTTP 503 for
board graph activation, so this run verifies the entry point only.
[Baseline captures](output/playwright/r5-operator-baseline).
[Lite captures](output/playwright/r5-operator-candidate).
[Pixel measurements](inventory/visual-comparison-lite-operator.json).
[Source audit](inventory/ui-preservation-source.json).

After restoring starter graph initialization, the candidate passed all
20 Playwright cases. The Knowledge Graph cases now wait for the empty
state from a successful graph read on desktop and mobile. The earlier
baseline cold-start graph captures are retained as evidence of its HTTP
503 condition. [Updated Lite captures](output/playwright/r5-board-graph-candidate).
[Installed graph evidence](inventory/lite-starter-graph-verification.json).

The paired Guidelines runs exercised the original catalog and board
panels. The first capture in each pair shows the adopted global revision
with the inline rule at priority 0. The second shows the default revision
still pinned on a separate board after restart. Removing an inherited
binding now clears its row following HTTP 204. The panel uses the native
error response to report a failed removal.
[Tagged captures](output/playwright/r5-guidelines-parity/baseline).
[Lite captures](output/playwright/r5-guidelines-parity/lite).
[Paired Guidelines verification](inventory/r5-guidelines-parity-verification.json).

The paired Kanban comparison created all three Card types through the
original modal and exercised the type filter, inline edit and dependency
picker. After restart, the Test showed its linked scenario and the Bug
showed the original Task in Done. The Stories comparison captured the
restored Story with its edited description and verified it after restart.
[Tagged captures](output/playwright/r5-kanban-preservation/baseline).
[Lite captures](output/playwright/r5-kanban-preservation/lite).
[Paired Kanban and Stories verification](inventory/r5-kanban-preservation-verification.json).

The persisted Readiness browser suite passed five cases using the original
Delivery components. The fixture supplies the Delivery Summary response,
and the browser opens Details through the existing button. The cases
verify the atomic change from generation g1 to g2, scope isolation,
independent Spec failures and accessible phase and freshness labels.
The 100 warm fixture openings had a maximum of 397.6 ms against the
one-second bound. [Browser measurements](inventory/r5-readiness-scenario-verification.json).

The installed Chromium run opened both original ambiguity gate controls from
Board Config, enabled them and set their limits to 3. A new browser session
displayed both limits at 3 after the server restarted using the same store.
The same controls then raised the limits to 4. The focused Quality Panel suite
recorded assessments through the form in both Review and Approved. The installed
runtime recorded the Review assessment through REST. Two Board activation
requests returned HTTP 503 after settings edits. Other activation calls and
the settings and transition calls succeeded.
[Board Config captures](output/playwright/r5-ambiguity-gates).
[Installed gate evidence](inventory/r5-ambiguity-gate-settings-verification.json).

The installed Board Config panel offered the native checklist controls on a
fresh Board. Saving Blocking with Tab and Enter persisted the first
`/specify/v1` binding. The restarted panel showed the same mode and revision,
and the captured panels were pixel-identical. The REST gate decision and
Board graph activation both matched across launches.
[Checklist capture](output/playwright/r5-checklist-gate/checklist-policy.png).
[Installed verification](inventory/r5-checklist-gate-board-settings-verification.json).

Board Config retained the original resource coverage and auto-derivation
controls. The disabled coverage switch and selected Mockup type persisted in
a fresh Chromium session after restarting the installed package. Re-enabling
the gate exposed the same uncovered resource. Enabling auto-derivation
attached the source mockup to an existing Task and satisfied the gate.
[Disabled coverage](output/playwright/r5-resource-coverage-gate/resource-coverage-disabled.png) ·
[Reopened Board](output/playwright/r5-resource-coverage-gate/resource-coverage-reopened.png) ·
[Enabled automation](output/playwright/r5-resource-coverage-gate/resource-coverage-automation.png) ·
[Installed evidence](inventory/r5-resource-coverage-board-verification.json).

The source verifier compared the pinned Community tag with R5 commit
`3d4fd287` and its change matrix. All 736 original paths under
`frontend/src` are present. It found 668 identical files, 68 authorized
modifications and six classified additions. The per-path evidence includes
the governing matrix row. Paired visual and behavioral checks cover the
exercised workflows under A61.
[Frontend source audit](inventory/ui-preservation-source.json).

The current declaration audit verified 740 KEEP declarations in 28
changed modules. Each record binds its pinned file and candidate file to
the normalized TypeScript declaration digest.
[Declaration source evidence](inventory/r5-ui-declaration-source-evidence.json).

Paired browser tests cover negative canvas coordinates, resizing after a
drag, read-only zoom and fullscreen, Cognitive Center navigation and help,
evidence associations and directional lineage rendering. The KG Health
case checked responsive navigation and accessibility in both editions.
The revised onboarding assertions also passed in both editions, including
the welcome announcement and four dismissal paths.
[Browser results](inventory/r5-paired-playwright-results.json).

The shipped Board menu opened the Knowledge Graph in both editions.
Chromium distinguished an empty Board from a filter that hides all nodes.
The Retry action reloaded the graph. The node limit refetched 50 nodes,
and Load more appended five distinct nodes and then cleared the control.
The light and dark architecture visual resolver matrices passed against
the committed `v0.4.3` references.
[Native empty Board](output/playwright/r5-graph-browser/lite/graph-board-empty.png)
· [Relevance filter](output/playwright/r5-graph-browser/lite/graph-filtered-empty.png)
· [Paired verification](inventory/r5-graph-browser-and-registry-verification.json).

The shipped Sigma canvas exercised ForceAtlas2, node selection and neighbor
highlighting. The original preview and detail views opened with real
pointer clicks. The tooltips appeared after the hover delay and disappeared
when the pointer moved away. Both editions also matched the new light and
dark references generated from the pinned Community build.
[Layout](output/playwright/r5-sigma-interactions/lite/sigma-force-layout.png)
· [Tooltip](output/playwright/r5-sigma-interactions/lite/sigma-tooltip.png)
· [Paired verification](inventory/r5-sigma-interactions-and-snapshots.json).

Chromium verified Board selection, the five stage controls, Knowledge Graph
navigation and all five English Help section headings in both editions.
The native worker projected a Spec and its linked Card from separately
created REST fixtures. Selecting All in the shipped graph displayed both
entities in its accessible list with WebGL disabled in the browser.
[Board capture](output/playwright/r5-root-frontend/lite/home-board.png) ·
[Help capture](output/playwright/r5-root-frontend/lite/graph-help.png) ·
[Projected graph](output/playwright/r5-root-frontend/lite/projected-graph.png) ·
[Paired verification](inventory/r5-root-frontend-verification.json).

The paired Chromium scenario exercised archive and restore from the Specs
list, including Show archived. Activity preserved the previous and current
values for the Spec description and the Card title. The Spec's older markup
displayed as text. The dedicated imported Archives and Historical context
controls are classified as `NOT_IN_BASELINE`.
[Spec Activity](output/playwright/r5-native-activity/lite/native-spec-activity.png)
· [Card Activity](output/playwright/r5-native-activity/lite/native-card-activity.png)
· [Paired verification](inventory/r5-native-activity-preservation.json).

The Delivery flow preserves separate Implementation and Verification values
across the Kanban cover, Task details, Spec Coverage and the Test Card. At
390 by 844 in dark mode, the requirement matrix accepts keyboard focus and
scrolls horizontally. Escape restores focus to the same Kanban shortcut
after closing the Card. The installed browser scenario also follows native
links to criteria, inspection, test receipt, exception, record and execution.
The paired desktop captures of the Kanban cover and the Task Delivery panel
are byte-identical between the tag and the corrected source.
[Kanban capture](output/playwright/r5-delivery-accessibility/readiness-cover.png) ·
[Mobile Task capture](output/playwright/r5-delivery-accessibility/readiness-delivery-dark-mobile.png) ·
[Spec criterion](output/playwright/r5-delivery-accessibility/readiness-native-criterion.png) ·
[Verification details](inventory/r5-delivery-accessibility-verification.json).

Chromium also ran the native Spec rollup and Card history against a persisted
projection from the installed backend. The rollup showed 42% and 3 of 7
applicable obligations. After the native Card REST request, the browser
displayed the new association in Delivery record history and the Spec gate
remained blocked.
[Spec rollup capture](output/playwright/r5-native-delivery-canvas/native-delivery.png)
· [Card history capture](output/playwright/r5-native-delivery-canvas/native-card-association.png)
· [Verification details](inventory/r5-native-delivery-canvas-verification.json).

The installed wheel served the full Spec Coverage and Test Card Delivery
flows. Chromium exposed separate Implementation and Verification progress
bars, both with the accessible value of 42%, 3 of 7 applicable obligations.
The Test Card's View test results control opened Tests. After a native REST
association and page reload, the Delivery record detail showed the saved
justification and passed scenario.
[Installed Coverage metrics](output/playwright/r5-installed-native-delivery/installed-readiness-metrics.png)
· [Installed Card record](output/playwright/r5-installed-native-delivery/installed-delivery.png)
· [Verification details](inventory/r5-installed-native-delivery-browser-verification.json).

Chromium exercised the rebuilt Header with the keyboard in the installed
wheel. Desktop focus entered and stayed within Board until Escape restored
the menu button. Mobile focus returned to the menu after closing About.
The paired suite passed 20 cases on each runtime and captured 20 desktop
and 20 mobile pairs. Eighteen pairs were pixel-identical. The mobile menu
captures show the approved Presets removal and the retained navigation
entries. The per-image differences and focus snapshots are available in the
[Header verification](inventory/r5-header-keyboard-verification.json).

The short-viewport About probe opens the original branding and terms in one
keyboard-scrollable region with a visible Close control. At 390 by 320,
the installed candidate reached the license footer with End and the product
heading with Home. The existing desktop and mobile suite passed its 20
cases on this wheel. The comparison reuses the tagged captures because
the additional About assertions apply only to Lite.
[Previous layout](output/playwright/r5-about-scroll/390x320-previous.png) ·
[Start of About](output/playwright/r5-about-scroll/390x320-licensing-start.png) ·
[End of the license](output/playwright/r5-about-scroll/390x320-licensing-end.png) ·
[Verification details](inventory/r5-about-scroll-verification.json).

The installed lineage dialog now wraps its existing header controls on narrow
screens. Chromium verified that all six controls stay within the dialog and
receive pointer input at 320, 390 and 430 px in both layouts. Closing the
dialog restores focus to its trigger. The 1440 px fullscreen header matched
the prior wheel across 81,664 pixels. That comparison also captured the
selected-node panel overlapping the graph legend on narrow screens.
[Previous 320 px fullscreen](output/playwright/r5-lineage-narrow/previous-fullscreen-320.png) ·
[Current 320 px fullscreen](output/playwright/r5-lineage-narrow/lite-fullscreen-320.png) ·
[Current 390 px dialog](output/playwright/r5-lineage-narrow/lite-contained-390.png) ·
[Lineage accessibility evidence](inventory/r5-lineage-narrow-verification.json).

The current lineage dialog keeps the stage legend, selected node and Status
colors in a scrollable area above the canvas on narrow screens. Chromium
checked separation from the minimap and tested the expanded status legend.
At 320 × 440 px, Tab revealed Show details. Enter opened the Spec and Escape
closed the detail and then the graph, restoring focus to the original trigger.
The 1440 × 900 px fullscreen image matched the preceding wheel across all
1,296,000 pixels.
[Previous overlap](output/playwright/r5-lineage-overlays/previous-contained-320.png) ·
[Current 320 px dialog](output/playwright/r5-lineage-overlays/lite-contained-320.png) ·
[Short viewport focus](output/playwright/r5-lineage-overlays/lite-short-viewport-focus.png) ·
[Chromium and bundle evidence](inventory/r5-lineage-overlays-verification.json).

Chromium navigated Board Config and Global Default at 1440 × 1000 and
390 × 844. Arrow keys, Home and End moved focus without loading the global
template. Enter loaded the active-template state through REST. Tab entered
the selected panel, Shift+Tab returned to its tab, and Escape restored
focus to the Header menu. The pinned and Lite tab strips matched exactly.
That mobile capture also recorded the clipped right edge of Save as new
version in Global Default.
[Mobile tab strip](output/playwright/r5-board-tab-navigation/lite/mobile-board-tabs.png)
· [Mobile Global Default](output/playwright/r5-board-tab-navigation/lite/mobile-global-default-keyboard.png)
· [Paired verification](inventory/r5-board-tab-navigation-verification.json).

The installed tag and preceding Lite wheel clipped Save as new version
at 390 px and clipped both Discard and Save at 320 px. The updated action
row wraps within the same Global Default panel. Chromium verified all four
controls at 320, 390, 768 and 1440 px and repeated the 320 px check with
an unsaved draft. The 768 and 1440 px action-strip captures match across
all three versions. At 320 px, keyboard activation saved version 1 and
reopening the panel returned the persisted validation setting.
[Tagged 320 px capture](output/playwright/r5-global-default-responsive/baseline/template-actions-320.png)
· [Lite 320 px draft](output/playwright/r5-global-default-responsive/lite/template-actions-320-dirty.png)
· [Responsive verification](inventory/r5-global-default-responsive-verification.json).

Both installed editions passed 20 Chromium cases in dark mode at 1440 ×
1000 and 390 × 844. The suite covers the five primary stage views, the
header and its retained dialogs, and the keyboard theme switch across
reload. The two Knowledge Graph views returned the loaded empty state on
each server. 19 of 42 screenshot pairs match pixel for pixel.
The report records the differences and the four Lite accessibility
captures. The Lite visual run used a disposable home prepared with init.
Its first cold launch reached the 240-second readiness timeout. In both
mobile Analytics captures, the end-date input extends beyond the visible
right edge. Three captures have different loading states. Populated
detail and canvas states outside the suite remain
part of the broader visual acceptance.
[Dark theme comparison](inventory/r5-dark-theme-pair-verification.json).

On the previous installed source, the open Knowledge Graph controls left
part of the empty guidance and Help outside the viewport at 320 and 390
px. The controls now stack above the original canvas on narrow screens.
Both themes fit the measured controls. Keyboard collapse and expand
transfer focus and preserve the saved preference. The measured control
positions at 768 and 1440 px match the previous wheel. The packaged Sigma
renderer kept an open node detail panel visible after resizing to 390 px.
The mobile node preview and its Show more action passed along with the
desktop ForceAtlas2 test and 28 focused frontend cases.
Both light desktop and tablet captures match pixel for pixel. The dark
captures differ inside the sidebar where the Lite images show node count badges.
[Mobile Knowledge Graph verification](inventory/r5-mobile-knowledge-controls-verification.json).

The comparison was repeated after the empty global Guidelines catalog and
the seeded Local Agent records loaded. All 16 Chromium cases passed across
the two installed editions, both themes and both viewport sizes. The four
Guidelines screenshot pairs match pixel for pixel. The loaded Agents
captures show the enrolled agent and its board assignment in both
editions. The comparison records the R04 preset and override differences.
At 390 px the Guidelines search field is clipped in both editions.
[Settled Guidelines and Agents comparison](inventory/r5-settled-guidelines-agents-verification.json).

At 320 and 390 px the Guidelines navigation and content now share a
vertical scroll area. The heading and original actions wrap inside the
modal. The installed Chromium cases verified the search field, all three
views and keyboard access in both themes. The dialog captures at 768 and
1440 px match the previous package pixel for pixel. The 87 focused
Guidelines and Waivers tests passed.
[Responsive Guidelines verification](inventory/r5-guidelines-layout-verification.json).

The previous package clipped the Analytics date range and export at 320
and 390 px in both themes. The updated toolbar wraps the original controls
and names both date inputs. Chromium verified the overview at 320, 390,
768 and 1440 px and included Bug clusters in the 390 px Board view.
At 320 px the date controls and CSV export were reachable with Tab. The
native endpoint downloaded a CSV for the edited range. The desktop
control strip matches pixel for pixel in both themes.
[Installed Analytics date controls](inventory/r5-analytics-date-layout-verification.json).

Chromium opened Coverage inside the Spec editor on the installed tags and
the current Lite wheel. The same persisted requirement appeared in the
delivery matrix and the planning meter showed 0 of 2 in both editions at
1440 × 960 and 390 × 844. Both stores reported unavailable graph details
and unconfirmed delivery. The Lite tab opened with Enter and retained its
focus indicator. The Lite reference gate is visible above Coverage. The
paired screenshots have matching modal dimensions in each viewport.
[Tagged desktop](output/playwright/r5-spec-modal-coverage/baseline/spec-coverage-desktop.png) ·
[Lite desktop](output/playwright/r5-spec-modal-coverage/lite/spec-coverage-desktop.png) ·
[Tagged mobile](output/playwright/r5-spec-modal-coverage/baseline/spec-coverage-mobile.png) ·
[Lite mobile](output/playwright/r5-spec-modal-coverage/lite/spec-coverage-mobile.png) ·
[Packaged UI and fixture evidence](inventory/r5-spec-modal-coverage-verification.json).

Chromium opened populated Refinement Details, answered Q&A and the Knowledge
preview under Resources on both installed editions. Both rendered all nine
Refinement tabs in the same order. On mobile, End and Home moved focus while
Enter selected the focused tab. Scrolling brought the Knowledge body above
the fixed footer. All four 390 × 844 pairs match pixel for pixel. At 1440 ×
960, Details and Q&A differ by 12 background pixels each. The Knowledge
preview differs by 1,069 pixels, including the generated resource ID.
[Tagged captures](output/playwright/r5-refinement-detail/baseline) ·
[Lite captures](output/playwright/r5-refinement-detail/lite) ·
[Refinement detail verification](inventory/r5-refinement-detail-visual-verification.json).

Both installed editions opened the Flow Health policy through Board
settings and saved the general, rejected and per-state thresholds with
Tab and Enter. Each reopened the saved policy after restart at 390 by
844 and restored defaults using the keyboard. All three desktop captures
at 1440 by 960 and both mobile captures match pixel for pixel.
[Tagged captures](output/playwright/r5-flow-health-policy/baseline) and
[Lite captures](output/playwright/r5-flow-health-policy/lite).
[Installed policy evidence](inventory/r5-flow-health-policy-verification.json).

The installed Card modal opened Comments, Q&A, Dependencies, References and
Activity in both editions. A comment, question and answer submitted through
Chromium were read back through REST along with the linked Card and activity
events. At 390 × 844, Arrow Right moved focus from Q&A to Comments, Enter
selected Comments and Escape closed the Card in both editions. Q&A and
Dependencies match pixel for pixel at 1440 × 960 and 390 × 844. Comments
and Activity include capture-specific timestamps and events. Both References
panels show the parent Spec and Open graph. Lite also shows the Reference gate.
The pixel comparison used all pixels in each capture.
[Tagged captures](output/playwright/r5-card-collaboration/baseline) ·
[Lite captures](output/playwright/r5-card-collaboration/lite) ·
[Card collaboration verification](inventory/r5-card-collaboration-visual-verification.json).

The packaged diagram comparison follows module imports from each HTML
entrypoint. All 27 inventoried diagram modules match after resolving
the generated asset names. The installed HTTP check matched the bundled
module bytes in both editions.
[Packaged resources](inventory/r5-packaged-diagram-resources.json).

Chromium opened the same two Card requirement matrices in two copies of the
installed Lite home. Both Cards showed two Verified rows in the first copy.
In the second copy, both Authorization rows showed Failed with the recovery
instruction. Both Payment rows stayed Verified. The same native titles and
verification states were read through the Spec and scoped Card REST projections.
[Payment verified](output/playwright/r5-installed-two-basis/both-verified-task.png) ·
[Authorization verified](output/playwright/r5-installed-two-basis/both-verified-authorization.png) ·
[Payment after the independent failure](output/playwright/r5-installed-two-basis/auth-failed-task.png) ·
[Authorization failure](output/playwright/r5-installed-two-basis/auth-failed-authorization.png) ·
[Installed two-basis evidence](inventory/r5-installed-two-basis-readback.json).

Chromium submitted a progress update from the Card Delivery panel. The form
asked for the change and the optional remaining work. The installed service
returned HTTP 201 and the panel displayed both strings in the saved history.
[Saved progress](output/playwright/r5-installed-two-basis/human-progress.png).

A second installed My Board run executed both Git-backed checks through the
registered native runner. Chromium reopened the two Card matrices after the
REST reset and fresh association of both results. Both Cards showed both rows
as Implemented and Verified.
[Payment restored](output/playwright/r5-installed-two-basis/live-restored-payment.png) ·
[Authorization restored](output/playwright/r5-installed-two-basis/live-restored-authorization.png).

Chromium moved an In Progress Card to Validation through the human delivery
report on the installed Lite service. The form accepted the declaration
and remaining work. My Board displayed the saved declaration and kept
the technical verification still pending visible.
[Completed form](output/playwright/r5-installed-two-basis/human-report-form.png) ·
[Saved delivery](output/playwright/r5-installed-two-basis/human-report-submitted.png) ·
[Native receipt and restart](inventory/r5-installed-two-basis-readback.json).

The existing Ideation Evaluation and Refinement Validation panels show
the disabled ambiguity gate with its Board policy and effect, including
when there is no current assessment. The installed UI retains the existing
assessment and override permissions. The desktop captures use the
same disposable Board before editing and after restarting the CLI. The
mobile captures show the same policy after the native transitions.
[Desktop Ideation](output/playwright/r5-ambiguity-gate-visibility/ideation-disabled-after-restart.png) ·
[Desktop Refinement](output/playwright/r5-ambiguity-gate-visibility/refinement-disabled-after-restart.png) ·
[Mobile Ideation](output/playwright/r5-ambiguity-gate-visibility/ideation-disabled-mobile.png) ·
[Mobile Refinement](output/playwright/r5-ambiguity-gate-visibility/refinement-disabled-mobile.png).

The declaration comparison against Community `v0.4.3` now covers the remaining
148 entries. The source replay records 76 unchanged `KEEP` declarations in
edited files. The reviewed changes include Analytics date controls, the
existing Board settings, Mermaid authoring, read-only historical guideline
metrics, local Agent credentials, and Card and Spec delivery controls. The
report links each declaration to the pinned source and the applicable tests.
[UI declaration qualification](inventory/r5-remaining-ui-declaration-qualification.json).


The current installed comparison ran all 80 combined Chromium cases against
the Community tag and the exact Lite wheel in light and dark modes. It
verified the bytes of all 77 tagged assets and 78 Lite assets served by the
two local runtimes. There are 42 desktop pairs and 42 mobile pairs across
the two themes, with 40 pixel-identical pairs. The focused Design System
rerun added eight passing cases with the same settled catalog on both
editions. It replaced the captures taken during the initial catalog load.
The 390 px Design System images show the search control clipped in both
editions. The largest other mobile differences occur where Analytics,
Guidelines and Knowledge Graph controls fit the narrow layout in Lite.
[Tagged captures](output/playwright/r5-installed-visual-current/baseline) ·
[Lite captures](output/playwright/r5-installed-visual-current/lite) ·
[Per-image comparison](inventory/r5-installed-visual-comparison.json).

The populated replay used matching native REST fixtures in both installed
editions. Chromium opened the five stage lists and details, Task Comments
and Task Q&A, at both viewport sizes in both themes. The native mobile
sidebar control opened the full board workspace before navigation. This
added 48 pairs, of which 24 were pixel-identical. The Spec details show
the Lite Reference gate above the preserved sections. The raw pixel
counts also retain transient graph notices and in-flight progress
indicators.
[Populated Community captures](output/playwright/r5-installed-populated-current/baseline) ·
[Populated Lite captures](output/playwright/r5-installed-populated-current/lite) ·
[Per-image comparison](inventory/r5-installed-visual-comparison.json).

The installed Design System regression reproduced search clipping at 320 px
on the preceding Lite wheel in both themes. On the corrected wheel, the
same browser checks verified search width, keyboard focus and filtering at
320 and 390 px. The desktop panels matched the preceding Lite wheel pixel
for pixel in both themes. Chromium also exercised the populated catalog at
320 px, saving a global default, associating the system with its board and
editing its structured tokens before verifying the linked version in the
native mockup preview.
[Design System layout captures](output/playwright/r5-design-system-layout) ·
[Wheel and browser evidence](inventory/r5-design-system-layout-verification.json).

### Task allocation explanations

The installed Spec validation panel showed the Task allocation gate as Off
with its Board policy reason. The operator cleared the exception in Board
Settings and reopened the same Spec. The gate showed Required and named the
Lite Task link action. The saved override read back as false through REST.
[Task allocation gate captures](output/playwright/r5-board-gate-explanations).

### Declarations missing from the candidate

The pinned TypeScript comparison now checks for missing declarations
inside both KEEP and MODIFY surfaces. It identified 22 symbols or export
aliases absent from the current tree. Sixteen belong to the custom
Guideline metric editor. Two belong to the Help connection example and
the retired Agent preset warning. Four tab style constants moved into
`TAB_STYLES`.

The inventory binds each absence to its approved change and evidence.
CI rejects a new absence and a review for a declaration that has returned.
The focused suite passed 82 tests, including read-only legacy metrics,
Help entry points, reveal-once agent credentials, Board access and
keyboard navigation. The comparison covers declared symbols in the
frontend source. A61 remains partial for wider behavioral coverage.
[Reviewed declaration absences](inventory/r5-ui-declaration-absences.json).

### Spec keyboard navigation

The preceding installed wheel skipped the Spec title in the Tab order and
left focus outside the detail dialog after pointer activation. In the
corrected wheel, Chromium reached the title with Tab and opened the dialog
with Enter. Focus moved to Close, stayed in the dialog in both directions and
returned to the same title with Escape. The heading kept its announced name,
and the adjacent lineage action became visible on focus. The replay covered
1,440 and 390 px, with the Board sidebar collapsed at 390 px.
[Spec keyboard captures](output/playwright/r5-spec-keyboard) ·
[Installed wheel verification](inventory/r5-spec-keyboard-navigation-verification.json).

### Story, Ideation and Refinement keyboard navigation

The installed wheel opened each saved detail from its list with Tab and
Enter at 1,440 and 390 px. The named dialogs focused Close, wrapped Tab in
both directions and returned focus to the exact title button on Escape.
The Ideation and Refinement lineage and archive controls became visible on
focus. The mobile replay used the collapsed Board sidebar. The full
Refinement name remained available to assistive technology while the
visible heading was truncated at 390 px.
[Stage keyboard captures](output/playwright/r5-stage-keyboard) ·
[Installed wheel verification](inventory/r5-stage-keyboard-navigation-verification.json).

### Task board keyboard navigation

The installed Tasks board exposed separate controls for opening and moving
Task, Bug and Test cards. Tab reached each title and the named dialogs opened
with Enter at 1,440 px and Space at 390 px. The mobile replay used the
collapsed Board sidebar. Focus moved to Close, wrapped in both directions and
returned to the original title on Escape. Closing the linked Spec returned
focus to the link in the still-open Task.

At 1,440 px, the keyboard drag selected In Progress with one ArrowRight.
Escape kept focus on the drag control and preserved the persisted order and
statuses. The keyboard and pointer each moved a different Test Card from
Not Started to In Progress through the existing drop handler. REST returned
both saved transitions.
[Task keyboard captures](output/playwright/r5-task-keyboard) ·
[Installed wheel verification](inventory/r5-task-keyboard-navigation-verification.json).

### Spec planning policy and applicability

The installed validation panel explained the two disabled resource checks.
Changing two switches in Board Settings persisted both policy edits through
REST. The same Spec showed Architecture Not applicable from the saved mark
and resource allocation Required for the uncovered mockup. Policy Compliance
showed Not applicable for the operator throughout. The browser verified the
changed view at 1,440 and 390 px with the Board sidebar collapsed at 390 px.
[Planning captures](output/playwright/r5-gate-status) ·
[Installed verification](inventory/r5-spec-planning-resource-status-verification.json).

### Bug regression policy

The Board form displays the current minimum severity alongside the regression
switch. With the gate off, the saved threshold stays visible in the disabled
control. The installed browser changed the Board policy at 1,440 px and
staged and saved a Global Default template at 390 px. The mobile replay
closed the existing guided tour and reopened the Board dialog before editing.
[Board settings captures](output/playwright/r5-bug-regression-settings) ·
[Installed verification](inventory/r5-bug-regression-settings-ui-verification.json).

### Board Settings and the active tour

The mobile control capture shows the tour covering Board Settings at 390 px.
The corrected dialog opens Global Default on mobile and desktop while the
guide is paused. Closing the dialog restores its opener's focus and reveals
the same guide step. The Evidence Gate banner uses the same pause behavior.
[Desktop and mobile captures](output/playwright/r5-board-tour-pause) ·
[Installed verification](inventory/r5-board-tour-pause-verification.json).

### Coverage exception precedence

At 1,440 px, the installed browser saved the Board's Skip test coverage
setting in both directions and reopened the Spec after each change. With
the Board bypass active, both coverage checks showed Off with the Board
reason. The validation summary displays an exception notice only when the
Spec exception applies. Clearing the bypass displayed one exception and
the Spec reason on both checks.
[Planning captures](output/playwright/r5-planning-exception-precedence) ·
[Installed verification](inventory/r5-planning-exception-precedence-verification.json).

### Agents keyboard navigation

The installed Agents panel receives focus on its close button when opened
by keyboard from the Header. Tab wraps in both directions, Board Access
remains available, and Escape returns focus to the Header menu. Chromium
verified the flow at 1,440 and 390 px with a disposable Board.
[Desktop and mobile captures](output/playwright/r5-agents-keyboard) ·
[Installed verification](inventory/r5-agents-keyboard-verification.json).

### Help Guide keyboard navigation

At 1,440 and 390 px, the installed Help Guide wrapped focus within the
visible controls from both the Header menu and the Board's contextual
Checklist help. Escape closed Help and restored the opener. A second
Escape closed the Board dialog and returned focus to the menu. The
mobile topic selector was operable with the keyboard. Board Settings
help now records the native default of three scenarios per Test Card.
The two sampled captures matched byte for byte between the wheels.
[Desktop and mobile captures](output/playwright/r5-help-keyboard) ·
[Installed verification](inventory/r5-help-keyboard-verification.json).

### New Card keyboard navigation

The New Card dialog focuses Title on opening, keeps Tab within the form
and restores focus to Add card on Escape or after creation. At 1,440 and
390 px, Chromium created a Task, a Test Card and a Bug on the Board with
a limit of four scenarios, then created a Test Card on the Board with
a limit of one. The dialog reported the count and enforced each Board's
limit. The REST API returned 201 for all eight Cards and returned their
saved fields on readback.
[Desktop and mobile captures](output/playwright/r5-card-creation-keyboard) ·
[Installed verification](inventory/r5-card-creation-keyboard-verification.json).

### Tagged Sigma canvas interactions

The UI census links the tagged GraphCanvas, NodeDetailPanel, NodeTooltip
and NodePreviewPanel declarations to their rendered captures. The
paired Chromium run exercised pointer selection, the delayed tooltip,
the click preview and the double-click detail panel. It used controlled
graph rows and live-stream frames to reproduce the UI states.
[Tagged captures](output/playwright/r5-sigma-interactions/tag) ·
[Lite captures](output/playwright/r5-sigma-interactions/lite) ·
[Interaction evidence](inventory/r5-sigma-interactions-and-snapshots.json).

### Keyboard navigation in node details

The node preview opens details with Enter. Focus moves to the details
dialog and cycles through its controls. Back stays reachable when a
related node is open. Back shows the original node, and Escape restores
focus to the preview's Show more button.
[Desktop and mobile captures](output/playwright/r5-kg-detail-keyboard) ·
[Keyboard verification](inventory/r5-kg-detail-keyboard-verification.json).

### Keyboard navigation in Global Discovery

The search field has an accessible name. Tab moves to the title in the
result table, where Enter and Space open its node details. Escape returns
focus to that title. Both installed builds open details when the user
clicks a result row. The desktop and mobile captures use the same
controlled search result. The tagged graph capture also binds the sidebar
controls and the Refresh action to their original declarations.
[Search captures](output/playwright/r5-global-search-keyboard) ·
[Keyboard verification](inventory/r5-global-search-keyboard-verification.json) ·
[Tagged capture bindings](inventory/ui-baseline-captures.json).

### Knowledge Graph Help keyboard and mobile layout

The graph toolbar, empty-state help button, and question-mark shortcut
open the same titled dialog. The graph's controls stop receiving input
while help is open. Tab and Shift+Tab cycle through the help controls.
Escape or the Close help button returns focus to the opener.

The desktop topic list and schema label remain visible. At 390 × 844,
the topic selector sits above the text, which occupies 99% of the
dialog width. The preceding installed build used 36% at that size.
[Paired help captures](output/playwright/r5-graph-help-keyboard) ·
[Installed verification](inventory/r5-graph-help-keyboard-verification.json).

### Keyboard resizing in graph controls

At 1440 × 1000 the separator receives visible focus by Tab. Left and
Right adjust the width, Home and End reach the 180 and 520 px limits,
and Enter restores 256 px. The rendered layout returned to the
keyboard-selected width after reload. Both builds supported dragging
and double-click reset.

At 390 × 844 the stacked controls retain the desktop width preference.
Focus moves to the matching button when the user collapses or expands
the controls. The two captures at this size match byte for byte.
[Paired controls captures](output/playwright/r5-graph-sidebar-keyboard) ·
[Installed verification](inventory/r5-graph-sidebar-keyboard-verification.json).

### Knowledge Graph agent guidance

The paired installed browser captures at 1,440 and 390 px show the
Knowledge Graph Help topic and the Global Discovery result panel. The
Help topic names the two public Knowledge tools and the native REST
routes. Global Discovery names its search route and identifies the MCP
option for canonical knowledge. The saved query still displays its
application operation identity. The Working-layer example uses a
controlled result row.
[Desktop and mobile captures](output/playwright/r5-knowledge-mcp-guidance) ·
[Installed verification](inventory/r5-knowledge-mcp-guidance-verification.json).

### Independent Delivery evidence after restart

Chromium opened both generated Tasks from the My Boards list. Each Delivery
matrix showed the current criterion and requirement titles, with two
implemented and verified rows and separate 100% progress bars. The first
capture includes the graph availability notice from the disposable fixture.
[Payment Task](output/playwright/r5-installed-two-basis-delivery/payment.png) and
[Authorization Task](output/playwright/r5-installed-two-basis-delivery/authorization.png).

### Human Task submissions in the installed Delivery tab

Chromium submitted the native update and delivery forms from the copied
Board. Both forms exposed two text fields and used the original Community
form declaration. The server generated the audit receipts and retained
them after restart. The captures include the graph availability notice
from the disposable fixture.
[Update form](output/playwright/r5-installed-human-delivery/human-update.png) and
[Delivery form](output/playwright/r5-installed-human-delivery/human-report.png).

### Impact evidence in an existing unlinked Task

The tagged and Lite packages both opened the legacy execution report for
an existing Task without a Spec. At 1,440 and 390 pixels, the impact editor
produced identical cropped PNGs. A missing impact claim kept the typed
report open, and the keyboard could add the file declaration and submit.
In both editions the normal status action for a linked Task opened the
human Delivery report form. The native delivery selection has separate
REST evidence.
[Tagged captures](output/playwright/r5-card-impact-selection/baseline) ·
[Lite captures](output/playwright/r5-card-impact-selection/lite) ·
[Paired application evidence](inventory/r5-card-impact-selection-browser-verification.json).

### Historical A/B delivery on the unified Lite wheel

The original edition 3 fixture passed all 11 Task delivery checkpoints on a
disposable copy. The matrix showed 100% implementation throughout and moved
from 0% verification to 66% in the controlled B-failure state, then to 100%
after both bases were associated again. The app saved both human submissions
with native receipts. Guided Help is visible in the original captures.
[Initial matrix, isolated failure, recovery and human submissions](output/playwright/r5-r64-historical) ·
[Checkpoint and receipt evidence](inventory/r5-historical-r6-fixture-evidence.json).

### Keyboard focus in imported Excalidraw diagrams

The installed Spec Resources dialog opened the original visual canvas for a
native Excalidraw import. Chromium captured the details dialog with focus on
Close at desktop and mobile widths. The browser verified the order of
dismissal and the editor restored focus to the original shape.
[Desktop](output/playwright/r5-architecture-keyboard/details-1440.png) ·
[Mobile](output/playwright/r5-architecture-keyboard/details-390.png) ·
[Installed verification](inventory/r5-architecture-keyboard-verification.json).

### Legacy architecture canvas in Spec Resources

The tagged application and the installed Lite wheel imported the same
Excalidraw scene into separate disposable Specs. Chromium captured the
embedded workspace, the fitted fullscreen canvas and the entity details
dialog at 1440 × 960 and 390 × 844. Both editions presented the same two
shapes and their connection. Double-click opened the store's details,
and the REST records were identical before and after viewing.

At 390 px the tagged three-column workspace clipped the fullscreen control
and required keyboard activation. Lite adapts the columns to the width of
the Spec dialog, and the fullscreen canvas fits within the viewport insets.
The installed regression covered pointer entry and exit at 390 and 320 px
and confirmed three columns in the expanded 1440 px dialog. Some captures
include an availability notice from the disposable Board.
[Tagged captures](output/playwright/r5-architecture-legacy-pair/tag) ·
[Lite captures](output/playwright/r5-architecture-legacy-pair/lite) ·
[Package and browser verification](inventory/r5-architecture-legacy-pair-verification.json).

### Architecture boundary editor in Spec Resources

Both installed editions rendered the same labels, inputs and add/remove
controls at 1,440 and 390 pixels. The focused field remained visible,
blank rows prompted for correction, and editing preserved punctuation
and row order through save and restart. The embedded responsive
workspace gives the editor different widths in the paired images.
[Tagged captures](output/playwright/r5-architecture-boundaries/baseline) ·
[Lite captures](output/playwright/r5-architecture-boundaries/lite) ·
[Browser and restart evidence](inventory/r5-architecture-boundaries-browser-verification.json).

### Current frontend preservation

The final A61 replay verified the original source paths and matched the
tagged Vitest and Playwright declarations to current results. Chromium
passed the native Board, Knowledge Graph and visual cases on the installed
wheel. The installed Delivery run preserved prior records and admitted
one native proof association on a disposable copy.
[Current frontend test and source reconciliation](inventory/r5-current-frontend-preservation.json).

### Production bundle module comparison

The pinned Community source rebuild assigned 377 application modules to
production chunks. Lite assigned 373, including 369 of those modules.
The eight dropped from the import graph belong to permission presets
(R04). Their Git blobs match the tag. The two Community entry points into
that code, Header and Agents, still ship in Lite. The comparison also
accounts for eight custom Guideline metric authoring exports (A1-13) and
five preset delta and ceiling exports (R04) in modules common to both builds.

All 79 final Lite outputs match the installed wheel by path, size and
SHA-256. The Community rebuild matched 46 of 78 outputs by path and hash
against the tagged distribution. The Community module comparison therefore
uses the pinned source rebuild. The focused Vitest run passed 384 tests
across 22 files, including Header, Agents, permissions, Guidelines and
Spec Validation.
[Production bundle verification](inventory/r5-ui-bundle-module-verification.json).

The Spec planning panel now explains the origin of a disabled Task
decomposition check in its existing disclosure. It distinguishes Board
policy from an exception recorded for the Spec. The validation summary
and panel tests passed against both explanations.
[Task decomposition policy verification](inventory/r5-decomposition-policy-origin-verification.json).

The existing New Board form now has an accessible dialog name and
associated field labels. The installed Chromium run verified initial
focus, wrapping Tab and Shift+Tab, and focus return on Escape from the
menu and sidebar. It also created and read back a Board at both widths.
[Board creation keyboard verification](inventory/r5-board-creation-keyboard-verification.json).

The Board sidebar keeps its existing collapse animation. When collapsed,
its controls leave the keyboard order. The Header button exposes the
disclosure state, the navigation landmark has a name, and the selected
Board is marked current in the list.
[Board sidebar keyboard verification](inventory/r5-sidebar-keyboard-verification.json).

When opening a Board, the interface keeps its content available while
retrying a transient graph activation error. In the installed Chromium
replay the corrected wheel recovered automatically after the storage window
reopened and cleared the progress notice.
[Board graph activation verification](inventory/r5-board-activation-retry-verification.json).

The original New Ideation, New Refinement and New Spec forms expose
dialog and field names. In desktop and narrow Chromium, they keep
Tab navigation inside the form and return focus to the launcher after
Escape. Removing a draft entry in Refinement or Spec returns focus to
the list input.
[Stage creation keyboard verification](inventory/r5-stage-creation-keyboard-verification.json).

### Spec cancellation confirmation

The cancellation dialog takes modal ownership from the Spec workspace
while open. At desktop and narrow widths, Tab stays in the confirmation,
and Escape or Keep spec returns focus to Cancelled. The Spec state
remains unchanged when the user dismisses the confirmation.
[Browser results and screenshots](inventory/r5-spec-cancellation-keyboard-verification.json).


### Stage creation forms

Chromium opened and dismissed New Story, Ideation, Refinement, Spec and
Card in the tagged and current installed applications at 1440 × 960 and
390 × 844 using the keyboard. All six fixture collections read back
unchanged. The browser recorded native keyboard focus before clearing
it in both editions for the light-theme captures. Seven full screenshots
matched. The other three pairs differed in the mobile backdrop and in
the rounded corners, with 21, 17 and 5 changed corner pixels. Form
interiors and the visible field counts and labels matched in all ten
pairs. Lite exposed named dialogs for all five forms and focused
`Close story` on opening New Story. The tagged UI left focus on the
New Story opener.
[Tagged captures](output/playwright/r5-stage-creation-visual-pair/baseline) ·
[Lite captures](output/playwright/r5-stage-creation-visual-pair/lite) ·
[Comparison and test evidence](inventory/r5-stage-creation-visual-pair.json).


### New Story field names

The existing New Story form now associates each visible label with its
control. Status exposes the existing conversion explanation. Chromium
verified keyboard entry and saving at desktop and mobile widths, with
native readback of both created Stories.
[Installed Story form evidence](inventory/r5-story-form-accessibility-verification.json).

### Native Excalidraw import dialog

The original Excalidraw import opens as a named dialog. The two-column
desktop layout becomes a scrollable single column on mobile. Chromium
verified focus on entry, cycling in both directions and returning to the
launcher on Escape. Both viewport runs imported using Enter and focused
the Architecture toolbar after saving.
[Desktop](output/playwright/r5-excalidraw-import-keyboard/import-1440.png) ·
[Mobile](output/playwright/r5-excalidraw-import-keyboard/import-390.png) ·
[Installed import results](inventory/r5-excalidraw-import-keyboard.json).

### Entity Export settings and preview

The final installed replay captured the settings and preview of both Story
and Spec at each viewport, for 16 frames. All eight downloads returned HTTP
200, both editions restored keyboard focus, and the two disposable databases
retained the source records after restart.
Three capture pairs matched pixel for pixel. In the tagged mobile Spec
settings capture, a temporary graph refresh banner covers the heading.
The viewport map uses the Story settings captures.
[Tagged frames](output/playwright/r5-entity-export-viewport-pair/baseline) ·
[Lite frames](output/playwright/r5-entity-export-viewport-pair/lite) ·
[Installed replay](inventory/r5-entity-export-viewport-pair.json).

In a separate dismissal replay, both editions restored launcher focus and
parent modal ownership after Escape from the Preview tab, Enter on Cancel,
or Space on the close button. The sandboxed Spec HTML preview received
focus through Tab at both widths. Inside that frame, Escape left the
dialog open and focus remained in the frame after 12 forward Tab presses.
The driver restored focus by targeting Cancel directly. The observed
frame behavior remains open under A62.

The tagged and Lite exports opened from Story and Spec and kept keyboard
focus inside the dialog. Both editions rendered the selected structural
preview and downloaded the report for the current scope. The HTML preview
used a sandbox, and the downloaded HTML contained the original Spec
description. The capture comparison includes the visible background.
The Story settings capture matched pixel for pixel. The Spec settings
pair differed by 644 pixels, and the two mobile previews differed by
16,132 and 16,138 pixels.
[Tagged captures](output/playwright/r5-entity-export/baseline) ·
[Lite captures](output/playwright/r5-entity-export/lite) ·
[Installed comparison](inventory/r5-entity-export-browser-verification.json).

### Populated stage views and Code Evidence

The capture catalog links the populated Stories, Ideations, Refinements,
Specs and Tasks views to their declarations in the tagged source. It also
includes Task comments, Q&A, Code Evidence and the Investigation Receipt.
[Rendered capture audit](inventory/r5-rendered-capture-coverage.json).

### Overview, menus and dialogs in both themes

The installed comparison captures the five stage overviews and the
original Board navigation, Help, About, Agents, Analytics, Knowledge
Graph, Guidelines, Design System and Board settings. The catalog maps
each tagged desktop and mobile image to its visible renderers. The RGB
replay confirmed the recorded comparison for all 84 pairs, including
40 pixel-identical pairs.
[Tagged declaration bindings](inventory/ui-baseline-captures.json) ·
[Overview capture audit](inventory/r5-overview-capture-coverage.json).

### Lineage canvas keyboard selection

In the installed Lite wheel, Tab reaches named nodes. Enter selects
the Bug in Origin / derivation and Space selects the Test in Dependencies.
The selected entity can be opened through Show details. Closing the
dialogs returns focus to the Lineage launcher. The browser exercised
both viewport widths without a pointer in the graph.
[Desktop capture](output/playwright/r5-lineage-node-keyboard/lineage-node-1440.png) ·
[Mobile capture](output/playwright/r5-lineage-node-keyboard/lineage-node-430.png).

### Investigation receipt keyboard navigation

The tagged and Lite receipt dialogs both cycle focus and return it to the
exact receipt launcher on Escape. In both editions, opening and cancelling
the revocation form moves focus to the document body. The comparison
covered desktop and mobile on disposable stores. This inherited issue
remains open under A62.
[Tagged receipt at 1440 and 390 px](output/playwright/r5-receipt-keyboard-verified/tagged) ·
[Lite receipt at 1440 and 390 px](output/playwright/r5-receipt-keyboard-verified/lite) ·
[Browser evidence](inventory/r5-receipt-revocation-keyboard-verification.json).

### Knowledge Graph node preview

At 1440 × 900 and 390 × 844, clicking a synthetic Bug in Sigma opened the
same preview text, confidence and relevance in both installed editions.
Enter on Close cleared the selection. At 390 px, the preview title widened
from 71 px to 294 px in Lite, and the pointer reached Zoom out. The tagged
minimap covered that target. These observations exercise the responsive
layout change around the retained preview renderer.
[Tagged captures](output/playwright/r5-node-preview-viewport-pair/baseline) ·
[Lite captures](output/playwright/r5-node-preview-viewport-pair/lite) ·
[Browser evidence](inventory/r5-node-preview-viewport-pair.json).

### Board, Analytics and Knowledge Graph history

The installed tag and Lite both opened the four SPA routes directly and
restored the matching view when navigating Back and Forward. Enter selected
each of the five SDLC panels and opened the Cognitive Action Center from
KG Health. Using the Action Center close button left KG Health visible at
the Board URL in both editions. The screenshots show the remaining panel
at 390 × 844. The replay logs record the URL.
[Tagged capture](output/playwright/r5-installed-navigation/tagged-mobile-kg-after-close.png) ·
[Lite capture](output/playwright/r5-installed-navigation/lite-mobile-kg-after-close.png) ·
[Browser evidence](inventory/r5-installed-navigation-verification.json).

### Metrics opt-in and settings

The installed editions rendered the startup Metrics prompt and the Metrics
panel from the Board menu at 1440 × 900 and 390 × 844. Enter dismissed the
startup prompt through Not now, and the dismissal survived reload.
The menu reopened Metrics by keyboard. Refresh returned the native
local summary, and Escape closed the panel. Both fixture summaries
reported Metrics Off before and after the run. Lite exposed a named
dialog and switch and initially focused Close. The focus outline
accounted for all 248 differing pixels in each pair.
[Paired screenshots](output/playwright/r5-metrics-panel) ·
[Browser and consent evidence](inventory/r5-metrics-panel-visual-pair.json).

### Task Validation thresholds

The historical Lite wheel exposed all three Task Validation inputs by
their visible names. The desktop keyboard replay saved Min Confidence
in Board Config and saved Max Drift in a new Global Default version.
The mobile browser reopened both forms and displayed the saved values.
Native REST confirmed the values and the preceding template version.
[Desktop and mobile screenshots](output/playwright/r5-task-threshold-replay) ·
[Installed threshold evidence](inventory/r5-task-threshold-labels-verification.json).

### Archived tagged captures

Desktop and mobile captures from the installed Community `v0.4.3` now
link to the declarations that render the recorded stage, menu, dialog or
panel. The catalog records the source report and checksum for every image.
[Baseline capture catalog](inventory/ui-baseline-captures.json).

### KG Health and Cognitive Action Center

Both installed editions opened KG Health from the Board menu. Enter
scrolled to Diagnostics and opened Cognitive Action Center on the empty
My Board fixture. Community `v0.4.3` and Lite showed the same headings in
all six pairs. The desktop Diagnostics captures show an unavailable graph
schema and a scheduler that had never run in Community. Lite shows graph
schema `0.8.0` and a completed tick. The desktop health signal counts
were three and two. The mobile counts were four and two. These captures
record the diagnostic state at the time of each run. The three frontend
renderer blobs match the Community tag. The scheduler diagnostics
function matches the Core tag when parsed as Python source.

| View | Community | Lite | Changed pixels |
| --- | --- | --- | ---: |
| KG Health desktop | [PNG](output/playwright/r5-kg-route-comparison/baseline/desktop-kg-health.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/desktop-kg-health.png) | 0 |
| KG Health mobile | [PNG](output/playwright/r5-kg-route-comparison/baseline/mobile-kg-health.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/mobile-kg-health.png) | 0 |
| Diagnostics desktop | [PNG](output/playwright/r5-kg-route-comparison/baseline/desktop-kg-diagnostics.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/desktop-kg-diagnostics.png) | 61,539 |
| Diagnostics mobile | [PNG](output/playwright/r5-kg-route-comparison/baseline/mobile-kg-diagnostics.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/mobile-kg-diagnostics.png) | 50 |
| Cognitive Action Center desktop | [PNG](output/playwright/r5-kg-route-comparison/baseline/desktop-cognitive-action-center.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/desktop-cognitive-action-center.png) | 0 |
| Cognitive Action Center mobile | [PNG](output/playwright/r5-kg-route-comparison/baseline/mobile-cognitive-action-center.png) | [PNG](output/playwright/r5-kg-route-comparison/lite/mobile-cognitive-action-center.png) | 0 |

[Installed route evidence](inventory/r5-kg-route-comparison.json).

### Retained dialogs and Analytics full views

Community `v0.4.3` and the installed Lite wheel ran in the light theme at
1440 × 900 and 390 × 844. The captures cover Onboarding, the Create Board
form, Coverage & Traceability, Delivery Intelligence, Flow Health,
KG Effectiveness and Bug clusters. Create Board used the same field values
in both editions and the test cancelled the form. The Analytics views opened
on the empty My Board fixture.

Ten of the 14 pairs matched pixel for pixel, including both Create Board
captures. Mobile Onboarding differed in the blurred Board list behind
the overlay. Flow Health displayed different timestamps and Board policy
identifiers. On mobile, Lite also wrapped the date controls according to
the approved responsive change. Desktop KG Effectiveness differed in
the graph diagnostics and update timestamp. Lite rendered an extra
Active Queue heading outside the captured viewport on mobile.

All five Analytics documents returned HTTP 200 without visible alerts.
Both final runs recorded zero domain writes and zero server errors.
Read-only SQLite checks confirmed the same Board identities and domain
counts before and after each run.
[Tagged captures](output/playwright/r5-retained-dialog-analytics/baseline) ·
[Lite captures](output/playwright/r5-retained-dialog-analytics/lite) ·
[Measured comparison](inventory/r5-retained-dialog-analytics-captures.json) ·
[Approved responsive change](inventory/r5-analytics-date-layout-verification.json).

### Standalone Guideline editor, Kanban and permission presets

In installed Community and Lite, the expanded Kanban column showed all
11 fixture cards and opened and closed with Enter at 1440 × 900 and
390 × 844. The Community desktop capture showed an update status under
card progress and differed by 37,539 pixels. The mobile crop differed
by six pixels near the bottom edge. The Guideline editor loaded the same
draft text and closed with Escape. Community showed custom metric
authoring. Lite applied the A1-13 restriction and retained the
system-owned Confidence metric.

Community exposed Presets and its editor at both viewports. Lite removed
the menu entry under R04. The 28 focused tests passed for the retained
permission components. Share was absent from both standalone menus because
both editions use the standalone adapter. The Lite browser run observed
one type of operational error, HTTP 503 from Board graph activation.
Both disposable databases passed integrity checks and retained all 11
fixture cards.
[Tagged captures](output/playwright/r5-standalone-editor-comparison/baseline) ·
[Lite captures](output/playwright/r5-standalone-editor-comparison/lite) ·
[Installed comparison](inventory/r5-standalone-editor-comparison.json).

### Spec cancellation, planning validation and Excalidraw import

Community v0.4.3 and Lite opened all three dialogs at 1440 × 900 and
390 × 844. The cancellation form kept confirmation disabled with a blank
reason. In Lite, the reason field had an accessible name and dismissing
the cancellation and Excalidraw dialogs returned focus to their launchers.
Closing the planning validation dialog moved focus to Close spec.

Planning validation reached the ready state with the same assessment
fields. Community opened the form from Approved and Lite opened it from
Review under R01. In the settled mobile capture, all 236 changed pixels
fall within the close button's focus indicator. The Excalidraw JSON editor
measured 44 px wide on mobile in Community and 324 px in Lite. The native
Spec and validation readbacks matched before and after each run. Both
disposable databases passed SQLite integrity checks.
[Tagged captures](output/playwright/r5-installed-spec-dialogs/baseline) ·
[Lite captures](output/playwright/r5-installed-spec-dialogs/lite) ·
[Installed comparison](inventory/r5-installed-spec-dialogs.json).

### First-access Terms and Board guideline configuration

Both installed editions opened Terms of Use version 0.2.0 at 1440 × 900
and 390 × 844. The acceptance button enabled after scrolling to the end.
Escape kept the dialog open. Lite focused the text region so End could
complete the scroll. The Community run used the mouse wheel. Neither
fixture recorded acceptance in the browser or installed server.
Both disposable first-access homes contained zero acceptance files after
shutdown.

The Board guideline dialog showed the active context-only revision
v1.0.0, a disabled save button and the message confirming that the exact
settings were already active. Enter closed the dialog in both editions.
The stored binding matched its initial readback. The Community capture
includes Add semantic metrics. Lite applies the A1-13 restriction to
that authoring control and retains the revision and Board policy summary.
All four disposable databases passed SQLite integrity checks.
[Tagged captures](output/playwright/r5-terms-guideline-configuration/baseline) ·
[Lite captures](output/playwright/r5-terms-guideline-configuration/lite) ·
[Installed comparison](inventory/r5-terms-guideline-configuration.json).

### Expanded Kanban and Global Discovery node details

The desktop and mobile expanded Kanban captures now identify both
KanbanColumnPage and the nested KanbanColumn. The tagged and Lite source
mount the page when selecting View all. The current captures and
comparison are linked below.

Global Discovery opened the full Retained Bug dialog in both installed
editions. The browser used identical controlled GET responses for the
graph, search, node and source. It exercised a missing source and a
resolved version 7 source link. Lite opened the result with Enter.
Community opened it by clicking the result row. Escape closed the dialog
and preserved the search term in both editions. The resolved dialog
differed by 63 pixels on desktop and 19 pixels on mobile.
[Expanded Kanban comparison](inventory/r5-standalone-editor-comparison.json) ·
[Tagged captures](output/playwright/r5-installed-node-detail-modal/baseline) ·
[Lite captures](output/playwright/r5-installed-node-detail-modal/lite) ·
[Installed node comparison](inventory/r5-installed-node-detail-modal.json).

### Spec decision and scenario verification editors

The Community and Lite decision editors selected the same functional
obligation and added an observable inspection condition for the entire
Spec. Both desktop and mobile pairs matched pixel for pixel. Cancel
discarded the draft in both installations.

The scenario editor offered the same four verification methods. In
both installations, selecting Inspection enabled Save without changing
the stored method. Community expanded the scenario by clicking its
title. Lite used Enter on the scenario button. The paired editor crops
had the same dimensions at each width, with 884 changed pixels on
desktop and 2,053 on mobile. REST confirmed the fixture Spec was
unchanged after the browser runs.
[Tagged captures](output/playwright/r5-spec-verification-editors/baseline) ·
[Lite captures](output/playwright/r5-spec-verification-editors/lite) ·
[Installed comparison](inventory/r5-spec-verification-editors.json).

The archived graph captures show the Help dialog and the Sigma node detail
sidebar. Both are tied to the declarations that rendered them.
[Tagged graph Help](output/playwright/r5-root-frontend/tag/graph-help.png) ·
[Tagged node detail](output/playwright/r5-sigma-interactions/tag/sigma-node-detail.png).

The retained graph captures cover an empty Board, a graph filtered to
zero nodes and pagination. The packaged frontend captures show the Board
landing view, graph navigation and the fallback list without WebGL.
[Tagged graph states](output/playwright/r5-graph-browser/tag) ·
[Lite graph states](output/playwright/r5-graph-browser/lite) ·
[Tagged packaged frontend](output/playwright/r5-root-frontend/tag) ·
[Lite packaged frontend](output/playwright/r5-root-frontend/lite).

### Spec dependency dialogs and lifecycle

The canonical inventory now binds the Dependencies tab, Add dependency
and Remove dependency dialogs to tagged desktop and mobile captures. The
paired captures show the unfinished prerequisite gate, the selected
prerequisite and the removal dialog before confirmation. The desktop
history shows the removal reason. The mobile history capture shows the
Removed only filter.
[Tagged captures](output/playwright/r5-spec-dependency-dialogs/baseline) ·
[Lite captures](output/playwright/r5-spec-dependency-dialogs/lite) ·
[Installed comparison](inventory/r5-spec-dependency-dialogs-verification.json).

### Spec project structure and verification editors

The desktop and mobile captures pair the native project node form,
acceptance criterion verification plan and requirement qualification
form. Each is bound to its tagged declaration in the UI inventory.
The test saved a file classified AS-IS, the covered aspect of an
acceptance criterion and the required functional profile. All three
values survived restart in both installed editions.

The qualification screenshots matched byte for byte at both widths.
The project-node and criterion screenshots differed in the full
workspace. In the desktop Lite captures, the Reference gate banner was
visible above each editor and moved its form lower in the viewport.
[Tagged captures](output/playwright/r5-spec-planning-editors/baseline) ·
[Lite captures](output/playwright/r5-spec-planning-editors/lite) ·
[Installed comparison](inventory/r5-spec-planning-editors-verification.json).

### Contextual controls on Tasks, in Spec Q&A and in Architecture

The installed editions preserved the Spec filter on Tasks and the
mention suggestions in Spec Q&A at both viewport sizes. Both let the
operator select and clear the linked Spec using the keyboard. Escape
left the Spec filter open. In Q&A, Escape closed the suggestion and
Enter inserted the selected mention while retaining input focus.
The Architecture connection panel opened from the arrow at both
viewport sizes. Both editions stored the interface link and the Curved
type after a version-checked save and restart. The tagged panel extended
15 pixels past the right edge at each width. The Lite panel fit and
kept the native connection controls.
[Tagged frames](output/playwright/r5-contextual-controls/baseline) ·
[Lite frames](output/playwright/r5-contextual-controls/lite) ·
[Paired replay](inventory/r5-contextual-controls-viewports.json).

### Tagged overlay declarations and calls

The viewport map checks matching named scenarios in both editions for
42 declarations. It links the two tagged Preset renderers to the R04
launcher change and to the runtime counts from the Header at both widths.
[Overlay viewport map](inventory/r5-overlay-viewport-capture-map.json).

### Stories Topic actions

Both installed editions opened the Topic action menu with Enter and
selected the matching editor when switching Topics. Merge required
confirmation, and Archive / delete opened the editor's impact summary.
Escape left the menu open in both editions. Enter on the launcher closed
it. At 390 px the Topics panel partially clipped Archive / delete before
activation. The browser exercised that action with Enter in both editions.
Six desktop and mobile capture pairs matched pixel for pixel. The disposable
Topics and their counts stayed the same after restart.
[Tagged captures](output/playwright/r5-story-topic-menu/baseline) ·
[Lite captures](output/playwright/r5-story-topic-menu/lite) ·
[Browser evidence](inventory/r5-story-topic-menu-browser.json).

The overlay census replays the tagged JSX and resolves component imports,
including re-exports. It lists exact rendered elements and lexical
call sites alongside known declaration-level captures. Shared dialogs
can have several callers with different actions or labels.

The Global Discovery desktop and mobile captures now also identify
`ScopedNodeDetail`, which renders the accessible Node detail dialog
within `NodeDetailModal`. The existing paired browser evidence covers
unresolved and resolved source views.
[Tagged overlay inventory](inventory/r5-tagged-ui-overlays.json) ·
[Installed node detail replay](inventory/r5-installed-node-detail-modal.json).

### Board tour, derivation context and submission guide

The capture pairs show the opening Board tour step, the expanded
Ideation description in the context selector and the native
Refinement submission guide. The desktop and mobile context-selector
PNGs and the mobile tour PNG matched byte for byte. The submission
guide shows each edition's supported workflow.
[Tagged captures](output/playwright/r5-help-context-guide/baseline) ·
[Lite captures](output/playwright/r5-help-context-guide/lite) ·
[Installed comparison](inventory/r5-help-context-guide-verification.json).

### Guideline retirement and policy exceptions

Paired desktop and mobile captures show the reason fields for
retirement, semantic waiver request, waiver approval and a binding
skip. The approval form is bound to both its action component and its
shared frame. The desktop retirement captures also show the authorized
change to custom metric authoring in the surrounding revision editor.
[Tagged captures](output/playwright/r5-policy-dialogs/baseline) ·
[Lite captures](output/playwright/r5-policy-dialogs/lite) ·
[Installed comparison](inventory/r5-policy-dialogs-verification.json).

### Standalone overlay exports and primary navigation

Share Board and the exported semantic waiver request were captured
through a source fixture with the real components and synthetic API
reads. The desktop and mobile PNGs matched between Community and Lite.
The standalone host's Share Board slot remains empty.

The navigation capture map links the four application routes and the
five Board tabs to existing paired screenshots at both widths.
[Tagged component captures](output/playwright/r5-unmounted-overlays/baseline) ·
[Lite component captures](output/playwright/r5-unmounted-overlays/lite) ·
[Navigation capture map](inventory/r5-ui-navigation-capture-map.json).

### Spec requirement authoring

Paired desktop and mobile captures show the four populated requirement
creation forms, the inline technical requirement edit and the saved
technical Task link with coverage at 1/1. The acceptance replay tracks
each native write and checks the saved records again after restart.
[Tagged captures](output/playwright/r5-spec-requirement-editors/baseline) ·
[Lite captures](output/playwright/r5-spec-requirement-editors/lite) ·
[Installed comparison](inventory/r5-spec-requirement-editors-verification.json).

### Board stage loading, error and empty states

The five native Board tabs have 30 desktop and mobile screenshot pairs
covering the pending read, an injected HTTP 503 and the empty view
after the native HTTP 200 retry. Twenty-six pairs matched pixel for
pixel. The four differences show a background Graph notification on
desktop and different horizontal positions in the recovered Tasks view.
The mobile Stories error view shows the same partially clipped
New Story label in both editions. The captures bind the native stage
renderers, the shared loader and paginator, and the empty Kanban column.
[Tagged captures](output/playwright/r5-board-stage-states/baseline) ·
[Lite captures](output/playwright/r5-board-stage-states/lite) ·
[Installed comparison](inventory/r5-board-stage-states-verification.json).

### Board stage keyboard navigation

Tab reaches all five view buttons in order. Enter and Space activate
the focused view and leave keyboard focus on its button. At 390 pixels,
the same focus clipping occurs on both wheels when moving forward to
Specs and backward to Ideations. The view activates and the native
server returns the expected content in both cases. The screenshots show
the cropped label and focus ring at the edges of the scroll container.
[Tagged captures](output/playwright/r5-board-stage-keyboard/baseline) ·
[Lite captures](output/playwright/r5-board-stage-keyboard/lite) ·
[Keyboard observations](inventory/r5-board-stage-keyboard-verification.json).

### Knowledge Graph Help topics

The pinned source links the Help panel's React body slot to its section
registry and to the Node Types and Connection Types catalog components.
The application source map also records the React mount, the Research
Decision component alias and the React Flow Lineage node registration.
[Tagged JSX inventory](inventory/r5-tagged-ui-renderers.json).

The desktop and mobile pairs show Overview and Connection Types.
Both editions expose the same five topic bodies and display schema
version 0.7.0. The Lite dialog uses a topic selector at 390 pixels,
where the available text width grows from 125 to 349 pixels. The
replay also records the Lite dialog's focus entry and restoration.
[Tagged captures](output/playwright/r5-tagged-graph-help-pair/baseline) ·
[Lite captures](output/playwright/r5-tagged-graph-help-pair/lite) ·
[Installed comparison](inventory/r5-tagged-graph-help-pair.json).
