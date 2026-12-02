# Changelog

## 0.1.3

- Add Chinese and English interfaces with a persistent language selector and a Windows display-language default.
- Translate menus, help, chart names, validation messages, preview captions and exported instructions.
- Preserve photos, chart geometry, selected settings and completed analysis when switching languages.
- Store language-independent light-source settings in project format v3; continue reading v1/v2 projects.
- Keep color calibration and firmware generation unchanged; no RAW or additional camera features.

Validation covers both languages at 100, 125, 150 and 200 percent DPI, state preservation and a real MPO workflow. Standalone exports in both modes are checked against version 0.1.2 firmware byte for byte. Offline checks are not hardware acceptance.

## Documentation update

- Use the full project name: Fujifilm FinePix REAL 3D W3 Stereo Color Calibrator.
- Publish repository descriptions, documentation and release notes in English.
- Update repository links and camera-model search terms.
- No changes to calibration, firmware generation or the desktop interface.

## 0.1.2

- Assume photographs were taken with official firmware; remove camera-name and source-confirmation fields.
- Simplify the workflow to adding photographs, reviewing the analysis and generating firmware, with a fixed bottom action button.
- Add 24-patch split-color comparisons, before/after rows and high-resolution PNG export.
- Support Windows Per-Monitor V2 DPI awareness; check layouts at 100, 125, 150 and 200 percent scaling.
- Include and verify the official Fujifilm FinePix REAL 3D W3 firmware 1.21 base.
- Preserve the left eye by default and match the right eye to it; optionally estimate a shared neutral white balance.
- Limit firmware changes to normal 3D single-shot color correction, without RAW export, extra menus or diagnostic features.

Validation included 13 local automated tests, a real MPO import-and-analysis workflow, and both generation modes in the standalone portable application. Identical inputs produced firmware byte-for-byte identical to version 0.1.1. These checks do not establish correct behavior on every camera or under every light source.
