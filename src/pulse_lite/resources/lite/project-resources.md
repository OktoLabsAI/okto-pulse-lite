# Project resources

Read `pulse_read` with `target_type: context` for effective guidelines and the
design system pin. Use their revisions when creating resources. The project
UI supports rich resource editing and preview.

Create a board with `pulse_project_save` and a unique request ID. To edit,
read the board with the `project` profile and send its revision with the
patch. For a new guideline binding on an existing board, preview its impact
in the project UI and submit the native preview receipt and digest. A null
design system removes the explicit link and restores any snapshotted default.
