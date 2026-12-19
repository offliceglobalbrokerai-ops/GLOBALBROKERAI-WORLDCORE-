# AI PERSONAL X — approved dashboard implementation

This directory contains the approved UI baseline for AI PERSONAL X.

## Design reference

- Specification: [UI_DESIGN_V1.0.md](./UI_DESIGN_V1.0.md)
- Required reference asset path: `assets/main-dashboard-reference.jpeg`
- The source image is the user's supplied dashboard screenshot from 2026-12-19. The binary asset has not yet been committed; do not substitute a generated image or a different screenshot.

## Non-negotiable visual direction

Implement the supplied reference composition:
- Windows-inspired wallpaper area on the left.
- Large translucent pale dashboard panel in the center/right.
- Horizontal category navigation at the top of the panel.
- Widget cards arranged in a compact grid.
- Narrow vertical quick-action rail at the far right.
- Original application icons on application tiles where permitted.
- White/light-blue surfaces, blue accent, rounded cards and restrained shadows.

Do not replace this with a conventional left-sidebar chatbot layout.

## Suggested frontend component structure

```text
ai-personal-x/
  app/
    shell/
      DashboardShell
      WallpaperPane
      DashboardPanel
      CategoryNavigation
      QuickActionRail
    widgets/
      WeatherWidget
      FeaturedContentWidget
      DateWidget
      WorldClockWidget
      DeviceStatusWidget
      VoiceControlWidget
      TranslationWidget
      AppTile
    pages/
      DashboardPage
      ProductivityPage
      WritingPage
      DesignPage
      LifestylePage
      LearningPage
      MediaPage
  assets/
    main-dashboard-reference.jpeg
  docs/
    UI_DESIGN_V1.0.md
    README.md
```

This is a proposed component map, not a claim that these source files already exist.

## Implementation milestones

### M1 — visual shell
- [ ] Create responsive three-zone dashboard shell.
- [ ] Add wallpaper pane and adjustable divider on desktop.
- [ ] Add translucent dashboard surface.
- [ ] Add horizontal category navigation.
- [ ] Add right quick-action rail.
- [ ] Match spacing, card radii, typography and color hierarchy to the reference.

### M2 — widget framework
- [ ] Build reusable widget card and grid.
- [ ] Add configurable widget placement and visibility.
- [ ] Add weather, date, clocks and device status adapters.
- [ ] Distinguish live, cached, demo and unavailable data states.

### M3 — application catalog
- [ ] Build application tiles with official icons where permitted.
- [ ] Add details and connection states.
- [ ] Implement provider authorization using supported OAuth/API flows.
- [ ] Store only least-privilege tokens securely.
- [ ] Add disconnect and revoke controls.

### M4 — assistant controls
- [ ] Add voice input states and explicit microphone permission.
- [ ] Add speech output and mute controls.
- [ ] Add screen-understanding control with platform permission.
- [ ] Show unmistakable listening/capture indicators.
- [ ] Require confirmation for consequential actions.

### M5 — responsive and accessibility
- [ ] Desktop: preserve all three zones.
- [ ] Tablet: reduce widget columns and compact the rail.
- [ ] Mobile: reflow widgets and move quick actions to a reachable navigation area.
- [ ] Add keyboard navigation, focus states and screen-reader labels.
- [ ] Respect reduced-motion and text scaling preferences.

### M6 — validation
- [ ] Add component and interaction tests.
- [ ] Add responsive viewport tests.
- [ ] Compare screenshots against the original reference image.
- [ ] Verify empty, loading, offline, permission-denied and error states.
- [ ] Confirm no placeholder data is presented as live.

## Acceptance gate

The design is accepted only when the implemented desktop dashboard visibly matches the supplied reference composition, the major navigation and controls work, responsive layouts remain usable, and all live integrations accurately report their connection and permission state.
