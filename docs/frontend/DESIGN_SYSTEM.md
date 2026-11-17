# Design System v2 – Your Order We Deliver

This is the visual and interaction system behind `static/style.css` and `templates/_macros.html`. Version 2 updated the first frontend using the **ui-ux-pro-max** design guidance. That guidance came from a design-system query for an enterprise logistics operations dashboard, followed by searches on specific usability topics. The SWE30003 brief's constraints still apply in full: HTML and CSS only, no JavaScript, no frameworks, no external requests, and the specified palette.

## 1. Direction

| Decision | Choice | Reason |
|---|---|---|
| Style | Minimalism / Swiss, set up for a data-dense dashboard | Recommended for enterprise dashboards and operational tools: clean grid, clear type hierarchy, low visual noise |
| Density | Standard–dense (4 px spacing rhythm, 12–24 px component spacing) | Office staff scan tables and queues, not marketing content |
| Motion | Subtle | One fade-up entrance for the page content (320 ms), short hover/press feedback (120–180 ms), all switched off for `prefers-reduced-motion` |
| Typography | Inter variable font, self-hosted in `static/fonts/` (SIL OFL 1.1) | Recommended for dashboards. Self-hosting avoids an external font CDN. Tabular numbers are used for figures and IDs |
| Palette | The brief's palette, unchanged except for secondary text | The design-system suggestion (tracking blue with an orange accent) was **not** used, because the brief fixes the palette and orange would clash with the amber warning colour |
| Themes | Light and dark. Users choose Light / System / Dark with the top-bar switch; System (the default) follows `prefers-color-scheme` | Each theme was contrast-checked separately, as the guidance requires. The switch is three links handled by a server route and a cookie, so no JavaScript is needed |

## 2. Tokens (CSS custom properties)

| Group | Tokens |
|---|---|
| Brand | `--c-navy #14213D`, `--c-sidebar #101827`, `--c-primary #2563EB`, `--c-primary-hover #1D4ED8` |
| Surfaces | `--c-bg`, `--c-surface`, `--c-surface-2`, `--c-surface-hover`, `--c-border`, `--c-border-strong` |
| Text | `--c-heading`, `--c-text`, `--c-text-2` (`#5B6B82` light / `#A6B3C8` dark), `--c-placeholder`, `--c-link` |
| Semantic | `--c-{success,warning,error,info}` plus `-text` and `-soft` pairs; `--c-blue-*` (in progress) and `--c-neutral-*` |
| Type scale | 12 / 13 / 15 (body) / 16 (inputs) / 18 / 20 / 24 / 30 px |
| Spacing | `--s-1`…`--s-12` (4 px rhythm) |
| Shape | radius 6 / 8 (inputs) / 12 (cards) / pill; elevation `--shadow-sm/md/lg` |
| Motion | `--dur-fast 120ms`, `--dur 180ms`, `--dur-enter 320ms`, `--ease-out` |
| Layers | `--z-sticky 20`, `--z-skip 100` |

Components use tokens only. The dark values apply when `<html data-theme="dark">` is set, or when `data-theme="system"` and the operating system is in dark mode. `data-theme="light"` forces light.

## 3. Components

* **Shell:** a sticky sidebar with four labelled groups (Overview, Requests and quotes, Delivery operations, Workforce and insights) and an accent bar marking the active page. The top bar holds the breadcrumb, a search box on every page, one primary "New request" button and the user chip.
* **Responsive navigation:** at 1200 px and above, the full sidebar. From 769 to 1199 px, a 96 px icon rail with short labels. At 768 px and below, a 4 × 2 tile grid above the page, so every destination and the current page are visible without scrolling.
* **Theme switch:** a three-option segmented control (sun / monitor / moon icons) with hidden text labels and `aria-current` on the active option.
* **Error page:** `error.html` (404 / 500) uses the same layout, with links back to the dashboard and requests.
* **Workflow stepper:** Request → Quote → Allocate → Fulfil, shown on the workflow pages so users can see where they are in the process.
* **KPI tiles:** label, figure with tabular numbers, colour-coded icon chip and a fixed caption explaining the figure. A missing value shows "—" and never a made-up number.
* **Dashboard pipeline:** six lifecycle stages with counts supplied by the backend, each with a coloured bar for its stage.
* **Tables:** labelled scroll regions with CSS-only edge shadows when more columns are off-screen; initials avatars next to names; routes shown as "From → To"; the selected row tinted with an accent edge; sortable headers using `aria-sort`.
* **Status badges:** a dot plus text with a tinted background, so colour is never the only signal.
* **Forms:** numbered section cards, 44 px inputs at 16 px text (avoids zoom on mobile), required/optional markers, help text, inline errors linked with `aria-describedby`, and an error summary that takes focus.
* **Segmented controls:** native radio buttons styled as segments (statistics period, availability type).
* **Confirmation step:** a native `<details>` disclosure for cancel, reject and deactivate.
* **Feedback:** alerts, flash messages (`role=status` or `role=alert`), empty states with a next action, and backend-dependency notes.

## 4. Guidance applied (from ui-ux-pro-max)

| Rule | How it is applied |
|---|---|
| `color-contrast`, `color-dark-mode` | Every text/background pair is ≥ 4.5:1 in both themes (see the testing checklist) |
| `focus-states`, `focus-not-obscured` | 3 px focus outline or ring; `scroll-padding-top` keeps focused fields clear of the sticky top bar |
| `skip-links`, `heading-hierarchy`, `keyboard-nav` | Skip link first; one `h1` per page; tab order matches the visual order |
| `error-summary`, `focus-management`, `error-placement` | Summary with linked messages and `autofocus`, plus an inline message under each field |
| `confirmation-dialogs`, `destructive-emphasis` | `<details>` confirmation; destructive actions in red, kept apart from primary actions |
| `primary-action` | One primary button per area: "New request" in the top bar, the submit button in each form |
| `nav-state-active`, `nav-label-icon`, `adaptive-navigation` | Icon plus label everywhere; active state shown by colour, weight and an indicator bar; sidebar, rail and tile grid by screen size |
| `number-tabular`, `line-length`, `heading-line-balance` | Tabular figures; subtitles limited to 68 characters; `text-wrap: balance` on headings |
| `sortable-table`, `data-table`, `empty-data-state` | `aria-sort` on sortable headers; statistics shown as tables and labelled progress bars; empty states for every list |
| `reduced-motion`, `transform-performance`, `excessive-motion` | Only opacity and transform are animated; one entrance animation; all motion off when reduced motion is requested |
| `viewport-units`, `horizontal-scroll` | `100dvh`; no page-level horizontal scroll at any tested width |
| `no-emoji-icons`, `icon-style-consistent` | One inline SVG icon set with a consistent 1.8 px stroke |

**Not applied (needs JavaScript, which the brief does not allow):** loading spinners on submit, toast auto-dismiss, inline validation on blur, and autosaving forms.
