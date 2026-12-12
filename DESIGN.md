# Home Assistant Updater design

Overview answers whether a change is running, what is waiting and when it can resume. It groups those answers with the primary actions, operational totals and installed versions.

## Visual system

Use a compact navigation rail, one primary action per toolbar and a cool neutral canvas with indigo interactive states. Keep the Updater mark and use the system font, tabular numerals for readings and versions, and borders around grouped information. Green indicates an affirmative system status. State is expressed in text alongside color.

The app uses local CSS and native controls. Light and dark themes share the same structure.

## Layout and behavior

At wider widths, the navigation sits on the left and live maintenance details precede system versions in reading order. At narrow widths, navigation scrolls horizontally and details stack. Primary controls retain a 44 px minimum height on touch layouts. A visible focus ring is available in both themes.

Live refresh keeps the action controls in place. Show a numerical progress value when the Supervisor reports one. Otherwise, describe the phase and use an indeterminate indicator. Show the next window for startup, queued work and deferred restarts. Show a planned queue and the submission time for pending requests. Reserve in-progress labels and percentages for work that has started. The dashboard renders the same service responses in either language.

Label active and preparing manual sessions as manual work and show the automatic schedule separately. Keep the start controls visible when an older request is waiting for the window. During the configuration check, show what must complete before installation. Keep the most recent cancelled or declined request in the activity summary.

Take README screenshots from the actual application running with a reproducible sandbox backend. Use English for the public screenshot and exclude production device identifiers, private addresses and tokens.

Show a Marketplace consent notice in Overview and on the affected items. Keep the queue available for packages the administrator has already allowed.
