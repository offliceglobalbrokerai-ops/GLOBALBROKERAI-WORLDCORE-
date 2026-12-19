# AI PERSONAL X — UI DESIGN V1.0

**Status:** Approved visual baseline  
**Product:** GLOBALBROKERAI WORLD CORE X / AI PERSONAL X  
**Target:** Desktop first; responsive adaptation for tablet and mobile  
**Source of truth:** User-provided reference image in the conversation (uploaded 2026-12-19).

## 1. Design decision

The user explicitly selected the supplied Windows-style dashboard reference as the main screen for AI PERSONAL X. This design replaces the earlier sidebar-and-greeting dashboard concepts. Future implementation must preserve this visual composition and may not redesign it without the user's approval.

This document records the approved design direction. It does not claim that the UI or integrations are already implemented.

## 2. Visual composition

The reference screen is a desktop dashboard with three principal zones:

1. **Left wallpaper zone**
   - Approximately one third of the desktop width.
   - Large Windows-inspired abstract blue/green wallpaper.
   - Kept visually open; it is not the primary widget workspace.
   - A vertical divider separates it from the dashboard. The divider may support resizing where technically appropriate.

2. **Central dashboard panel**
   - Large, light, translucent panel occupying most of the right-hand workspace.
   - Rounded outer corners and generous internal spacing.
   - Soft pale-blue/white surface, subtle shadows, clean card grid.
   - Widgets arranged in a compact, responsive grid.

3. **Right quick-action rail**
   - Narrow vertical strip at the far right.
   - Stacked circular/small icon controls.
   - Groups of primary tools near the top and secondary utilities near the bottom.
   - Tooltips and accessible labels required; icons alone must not be the only accessible names.

## 3. Top category navigation

A horizontal pill-shaped navigation bar sits near the top of the central panel. It is the primary way to switch dashboard categories.

Initial categories:
- My dashboard / Favorites
- Office and productivity
- Writing assistance
- Design and creativity
- Lifestyle
- Learning and education
- Media and editing

Labels must be localized from translation resources. The Czech default wording is subject to final copy review. Selecting a category changes the content in the central panel without changing the overall visual identity.

## 4. Widget layout

The default dashboard uses cards with varied widths and heights, matching the reference composition.

### Top row
- Weather card: current conditions, location, current temperature, short forecast.
- Featured wallpaper / visual card: user-selected background or featured content.
- Date card: weekday, day number and localized calendar date.

### Middle rows
- World clock card: selected cities and local times.
- System/device status card: battery or device status only where the platform exposes it.
- Activity or usage card: meaningful user-controlled metrics; do not fabricate health or activity data.
- Personal information card: optional user-selected content.
- Countdown / upcoming event card.
- Voice and screen-control card with microphone, speaker and visual-assistance actions.
- Translation / quick text card.
- Optional finance or market information card only when explicitly enabled by the user and backed by a connected data source.

### Bottom row
- Application/plugin tiles.
- Each tile contains the official application icon where permitted, service name and a short description.
- Clicking a tile opens its detail/connect flow or launches the connected capability.
- Users can add, remove, reorder and favorite tiles.

The exact widget set is configurable. The reference composition is the default arrangement, not a requirement to display personal or financial data without consent.

## 5. Voice and screen controls

The reference includes prominent circular controls for:
- Microphone / voice input.
- Voice output / mute.
- Screen vision or visual assistance.
- Additional assistant control.

Required behavior:
- Clear inactive, listening, processing, success and error states.
- Microphone permission requested before capture.
- Continuous listening is opt-in, visibly indicated and easy to stop.
- Screen capture or screen understanding requires explicit platform permission.
- Sensitive actions require confirmation.
- The demo must never imply that microphone or screen capture is active when it is not.

## 6. Right quick-action rail

The rail is reserved for frequently used assistant tools. Initial candidates:
- Assistant home.
- AI tools.
- Messages / notifications.
- Search.
- Writing / editing.
- Media.
- Utility tools.
- Settings / profile.

Final icon mapping and ordering will be defined during the detailed screen specification. All actions must have keyboard and accessibility equivalents.

## 7. Interaction rules

- The dashboard is a working application surface, not a static wallpaper mockup.
- Cards open useful detail views or execute their advertised action.
- Category selection changes the central dashboard content.
- Widget configuration is user-controlled.
- Application connection uses the provider's supported authorization flow (OAuth where available) and least-privilege scopes.
- A disconnected integration must show its disconnected state and offer a connect action.
- No fake connected status, fake live data or simulated success in production.
- Actions such as sending messages, booking transport, purchases or deleting data require a confirmation step.
- The interface must expose loading, empty, offline, permission-denied and error states.

## 8. Responsive behavior

### Desktop
Preserve the three-zone composition: wallpaper, central widget panel and right quick-action rail.

### Tablet
Keep the same visual language. Reduce widget columns and spacing. The quick-action rail may collapse to a compact edge toolbar. The wallpaper area may become narrower but must not obscure content.

### Mobile
Use the same cards, colors, typography, icons and category structure. Reflow the dashboard into a single-column or compact two-column layout. Move the right rail into a reachable bottom or edge navigation pattern. Do not simply shrink the desktop screenshot.

## 9. Visual system

- Primary identity: blue.
- Main surfaces: white and very light blue.
- Background: Windows-inspired abstract blue/green wallpaper, replaceable by the user.
- Cards: rounded corners, subtle elevation, clear spacing.
- Typography: clean sans-serif with strong contrast and readable sizes.
- Icons: consistent line/icon family; official brand icons for connected applications where permitted.
- Motion: restrained transitions; respect reduced-motion settings.
- Localization: support Czech first in this specification, with all visible strings externalized for multilingual rollout.

## 10. Accessibility and privacy

- Keyboard navigation and visible focus states.
- Screen-reader labels for every icon control.
- Sufficient contrast and scalable text.
- Reduced-motion support.
- Explicit consent for microphone, camera, screen capture, location and connected accounts.
- Per-integration permission review and disconnect controls.
- No sensitive widget content on a locked screen unless the user enables it.

## 11. Implementation breakdown

1. Build the desktop shell and three-zone layout.
2. Implement category navigation and responsive widget grid.
3. Build reusable widget/card components.
4. Implement right quick-action rail.
5. Add application tile catalog and connection states.
6. Add real weather, time, calendar and other data providers behind explicit interfaces.
7. Implement voice and screen-permission states.
8. Add responsive tablet/mobile layouts.
9. Add accessibility, localization and automated UI tests.
10. Validate the implementation visually against the user-provided reference image.

## 12. Acceptance criteria

- The main screen visibly follows the supplied reference composition.
- The earlier left-sidebar dashboard is not used as the main design.
- Category navigation, widget cards, application tiles and quick-action rail are functional.
- Desktop, tablet and mobile layouts are usable.
- Live data is clearly distinguished from demo/placeholder data.
- Permission-dependent capabilities never appear active without permission.
- No external integration is represented as connected until authorization and a real connection check succeed.

## 13. Reference asset

The original reference image was supplied by the user in the ChatGPT conversation on 2026-12-19. The binary image asset must be added to the repository at:

`docs/ai-personal-x/assets/main-dashboard-reference.jpeg`

The image should be copied unchanged. Do not crop, recolor, translate or replace the reference asset. Once committed, add it to this document with a relative Markdown image link.

---

**Design baseline:** AI PERSONAL X UI DESIGN V1.0  
**Change control:** Any change to the overall composition requires user approval.