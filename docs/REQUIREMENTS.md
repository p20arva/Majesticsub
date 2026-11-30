# Product requirements

## Identity and operating principles

Majesticsub is **The Visual Typesetting Assistant for Aegisub**. It is a companion application for `p20arva/Majesticsub`, initially targeting Windows 10 and Windows 11 with an English interface. It helps people create sophisticated anime typesetting without knowing ASS override tags. The visual workflow draws on video editors, image editors, and vector graphics editors.

- Major editing operations must be available visually. Numerical properties provide a second way to adjust objects.
- Work locally and non-destructively. Preserve original media. Keep cloud services optional and obtain explicit consent before uploading screenshots or media.
- Maintain an editable scene and animation model and export native ASS compatible with Aegisub.
- Keep application components modular and business logic testable independently of the UI.
- Use approved font sources with verified redistribution rights and retain license information. Avoid mandatory proprietary services and paid AI subscriptions.

## Smart Font Finder

- Import a screenshot from a file, drag and drop, or clipboard paste. Select an input region within the image.
- Identify candidate fonts and rank visually similar alternatives. Match the look of Japanese signs to fonts for Latin or another target script. Communicate uncertainty and avoid guaranteeing an exact identification.
- Download matched fonts automatically from trusted sources when the license permits it. Cache and deduplicate fonts, preserve licenses, and validate glyph coverage.
- Extract colors and estimate outline, shadow, blur, rotation, scale, spacing, and other visual properties.
- Generate ASS override tags and preview the output with actual ASS rendering. Transfer generated text objects to the Visual ASS Editor.
- Offer optional AI-assisted image analysis. Require explicit permission for any image upload to an optional cloud provider.

## Visual ASS Editor

- Load video and seek to individual frames accurately. Provide canvas zoom and pan, an eyedropper, and undo and redo.
- Create text objects. Use mouse selection boxes and transformation handles to move, rotate in 2D, tilt on the X and Y axes, scale, skew or shear, and move the rotation pivot. Expose numerical controls for these operations.
- Draw rectangles, rounded rectangles, ellipses, triangles, and polygons. Provide a pen tool, Bézier curves, and editable vector vertices.
- Edit fill, outline, shadow, blur, and opacity. Provide rectangular and vector clipping, inverse clipping, and masking.
- Support multiple objects with independent timelines, layers, ordering, grouping, and parenting.
- Provide keyframe animation, automatic keyframe creation, linear and hold interpolation, ease-in, ease-out, ease-in-out, and custom curves where feasible. Provide timeline zoom and frame snapping.
- Add motion tracking in a later release.
- Generate ASS tags and dialogue events. Import and export ASS files. Add an Aegisub Lua bridge and MKV font attachment support in later releases.

## Editable project and ASS output

The `.msub` project format will preserve objects, layers, keyframes, animation curves, styles, font references, and media references. ASS is the exchange and export format. The animation compiler will decide when to use native tags, segmented events, or sampled events. Report unsupported or approximate transformations, and verify rendering and timing behavior against the actual renderer. See [ASS limitations](ASS_LIMITATIONS.md).

## v0.0.1 acceptance scope

- Maintainable Python 3.12 project with a `src` layout, documentation, tests, and one version source.
- Resizable, dark PySide6 window with restored geometry, six application menus, both workspaces, settings, About, and a status bar.
- Extensible editor layout with tools, preview, properties, layers, timeline, and playback controls. Planned actions are labelled or disabled.
- Smart Font Finder layout with working local screenshot input and a translated text field. Recommendations, detected properties, and ASS tags are marked as planned.
- Versioned JSON projects with New, Open, Save, Save As, unsaved-change confirmation, friendly errors, and atomic saving where supported.
- Self-contained projects with the original decoded screenshot stored as lossless PNG. Screenshot additions, removals, and replacements count as edits. Schema 1 projects open without a screenshot and upgrade on save.
- Per-user settings and Windows scripts for setup, launch, and testing. Document local acceptance checks and any environment-specific test gaps.
- Develop on a feature branch and open a draft pull request where available. The owner completes local acceptance before tagging or release.

## v0.0.2 acceptance scope

- Play local MKV and MP4 with audio. Expose stream metadata, volume, mute, timeline and timestamp seeks, and first, last, previous, and next frame controls when the frame index can verify selection.
- Index actual source presentation timestamps without delaying first preview for a full scan. Flag unavailable timestamps and clear stale results on replacement.
- Provide an aspect-correct, zoomable Qt scene with actual libass rendering for external ASS, including paused frames, subtitle reload, and visibility controls.
- Store video and ASS references and a completed, validated decoded frame index in schema 4. Read schemas 1 through 3 and support missing media and relinking.
- Support bracket and arrow frame stepping, Space play or pause, and Home and End in the editor. Keep text editing and dialog input independent.
- Render authored ASS event times and gaps relative to the first displayed video frame, including after seeks and frame stepping.
- Support explicit local backend setup. Preserve Smart Font Finder and project functionality when media dependencies are missing.
