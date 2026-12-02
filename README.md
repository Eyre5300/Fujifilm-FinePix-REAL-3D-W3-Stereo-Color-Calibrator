# Fujifilm FinePix REAL 3D W3 Stereo Color Calibrator

Match the right-eye camera to the left-eye camera on a **Fujifilm FinePix REAL 3D W3**, using original MPO photographs of a 24-patch color chart. Generate camera-specific, color-only firmware based on official version 1.21.

[Download for Windows](https://github.com/Eyre5300/Fujifilm-FinePix-REAL-3D-W3-Stereo-Color-Calibrator/releases/latest) | [Changelog](CHANGELOG.md) | [MIT source license](LICENSE.txt) | [Third-party notices](THIRD_PARTY.md)

This is an independent community tool, not an official Fujifilm product. Version **0.1.3** provides **Chinese and English interfaces in one application**. Offline checks do not establish correct behavior on every camera or under every light source.

## Quick start

1. Download the **Windows-x64.zip** asset from Releases. Extract the entire folder and run `W3StereoCalibrator.exe`. No Python installation or separate firmware download is required.
2. Add original MPO color-chart photographs taken by **one camera running unmodified official firmware**. The tool assumes this source by default. No camera name or source checkbox is required. Do not mix cameras or use photographs already corrected by custom firmware.
3. Leave the light-source setting unselected to match the right eye to the left while preserving the left eye. Optionally select a known light-source temperature to estimate a shared neutral white balance from the chart's gray patches.
4. Check the automatically placed sampling boxes, then use the fixed bottom button to analyze all samples. If positioning is incorrect, open the chart-adjustment menu and select the centers of patches **1, 6, 19 and 24**, in that order. These are patch centers, not the chart's outer corners. Numeric coordinate editing is also available.
5. Review the split-color preview: **left half = left eye; right half = right eye; upper row = before; lower row = predicted after**. Switch samples to inspect each lighting condition. An asterisk marks a patch excluded from fitting. Full photographs and validation details are available separately.
6. Generate the firmware. Output defaults to a subfolder of Documents, named from the first photograph. The firmware version defaults to **1.22**. Change the output location or version in Settings if needed. The selected version must differ from the version currently displayed by the camera.

The official 1.21 base is included and checked automatically. Generation is blocked if sample validation fails. The program does not copy files to a memory card or flash the camera.

The window supports Per-Monitor V2 DPI awareness. Its primary button stays at the bottom, the color grid can scroll, and preview colors use measured values without additional display enhancement.

### Interface language

Use the **中文 / English** selector at the top right. On first launch, the application uses Chinese for a Chinese Windows display language and English otherwise. It remembers your choice for future launches in `%LOCALAPPDATA%\FujifilmW3StereoCalibrator\settings.json`.

Switching languages preserves imported photos, chart coordinates, selected light source, firmware version, analysis results and output folder. Menus, help, validation messages, chart names and exported preview captions follow the selected language. Exported instructions are named `README.txt` in English and `使用说明.txt` in Chinese. Windows file-dialog buttons follow the operating system's language.

You can override the startup language with `W3StereoCalibrator.exe --language en` or `--language zh`. This command-line override does not replace your saved preference. Language selection changes presentation only, not calibration parameters or generated firmware bytes.

## Sample requirements

- A conventional 6-by-4, 24-patch color chart, fully visible, with the bottom row running from white to black.
- Original two-eye MPO files saved by the Fujifilm FinePix REAL 3D W3. Screenshots, single-eye JPEGs and edited or recompressed exports are unsuitable.
- At least 12 valid colored patches and 3 valid gray patches. Glare, clipping, very dark exposures, motion blur or incorrect chart geometry can prevent validation.
- Multiple photographs from the same camera can improve lighting coverage. EXIF metadata cannot reliably establish whether a photograph came from official or modified firmware.

### Optional light-source temperature

The selected Kelvin value labels the calibration light source. Shared white balance is estimated from measured gray patches in the left-eye image; the right eye is then matched to that corrected target. JPEGs have already undergone the camera's white balance, so entering Kelvin cannot recover the original sensor color temperature. Changing only the Kelvin label for the same photograph does not invent a different correction.

This is not a creative warm/cool slider, and the tool does not certify absolute color accuracy. The correction is fixed and does not switch automatically with future lighting conditions.

## Firmware scope

- Color correction applies to the normal **3D single-shot** path. Calibration does not extend to 2D, video or continuous shooting.
- No RAW export, diagnostic fields or additional camera menus are added.
- The default mode preserves left-eye pixels. Optional shared white balance corrects both eyes.
- Version labels range from **1.22 to 1.39**, with 1.22 selected by default. The tool verifies its base file but does not detect the camera's installed version.
- Output includes `FPUPDATE.DAT`, `calibration.json`, lookup tables, full-photo previews, `color-comparison-N.png` and SHA256 checksums.
- Generated firmware belongs to the camera whose samples were measured. Share the tool so other owners can calibrate their own cameras; do not treat one camera's parameters as a universal profile.

The bundled base is the unmodified official **Fujifilm FinePix REAL 3D W3 firmware 1.21**:

```text
File:   w3cal/assets/FPUPDATE.DAT
Size:   23,725,128 bytes
SHA256: 5cdaa70342e5a16fbcf5c0838dcf0ca98020210470ad343412908c0ec333a4a4
```

It is loaded from the application's resources, never from an unrelated file in the current directory. Official camera information and update instructions are available from [Fujifilm](https://www.fujifilm-x.com/en-gb/support/download/firmware/cameras/real-3d-w3/).

## Calibration and validation

The tool reads both JPEGs and available exposure, ISO, aperture, focal-length, flash and white-balance metadata. Each eye has independent perspective geometry. A regularized **3-by-3 matrix in linear RGB** is followed by a smooth residual correction. Leave-one-patch-out checks select residual parameters; duplicate samples, gray levels and clipping are checked separately.

The right eye uses a 16-cubed lookup table. Optional shared white balance uses an 8-cubed left-eye table. Prediction reproduces the firmware's Q3 tetrahedral interpolation and spatial rounding, then recompresses JPEGs using the original quantization tables for a comparable baseline. Validation covers different sampling regions and an unfitted outer ring, with per-patch color and brightness limits.

Before export, the generated bytes are checked using the native loader, all 31 language-resource selections, both JPEG handoffs, lookup-table nodes, all six tetrahedral orders, repeated processing and boundary protection. Development checks also included full 3648-by-2432 two-eye pixel comparisons.

Hardware NAND/ECC, actual ISP/JPEG processing, cache coherency and RTOS scheduling remain simulation limits. Offline checks are not hardware acceptance. Reported relative color difference is a normalized linear-RGB distance, **not CIE Delta E**.

## Run from source

Use Python 3.12 with tkinter on Windows x64:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

The repository includes the original firmware base. `requirements-lock.txt` records the versions used for the published build.

### Build a portable Windows application

```powershell
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --onedir --name W3StereoCalibrator --collect-all unicorn --add-data "w3cal/assets:w3cal/assets" --manifest windows.manifest main.py
.venv\Scripts\python prepare_windows_exe.py dist\W3StereoCalibrator\W3StereoCalibrator.exe
```

Unicorn 2.1.4 has a documented issue with CFG-enabled PyInstaller launchers: [Unicorn issue 2281](https://github.com/unicorn-engine/unicorn/issues/2281), [PyInstaller documentation](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#windows-executables-and-control-flow-guard-cfg). The second command clears the generated application's CFG opt-in flag and updates its PE checksum, preserving DEP, ASLR and other flags. It does not change system security settings or camera firmware. Rebuilding the launcher with `--no-cfg`, as described upstream, is an alternative. Published applications include this compatibility adjustment.

### Tests and batch use

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

To include the native firmware integration check, first set:

```powershell
$env:W3_OFFICIAL_FIRMWARE = 'w3cal/assets/FPUPDATE.DAT'
```

Tests cover split-color eye order, both languages at 100/125/150/200 percent DPI, language switching and preferences, interpolation, multiple light sources and base-file integrity. The CLI's `--firmware` argument is optional; omitting it uses the bundled base. Use `--language en` or `--language zh` to choose exported captions and instructions. Project format v3 stores temperature as a number or null, independent of interface language; v1 and v2 projects remain readable.

There are no online services, telemetry or automatic updates. Private calibration photographs are not included.

## License and third-party content

The tool's original source uses the [MIT license](LICENSE.txt). Original Fujifilm firmware and third-party dependencies retain their own licenses and ownership; MIT does not cover the camera firmware. See [THIRD_PARTY.md](THIRD_PARTY.md).

Windows releases include dependency notices in `licenses`, a `THIRD_PARTY.txt` inventory, and corresponding Unicorn source in `thirdparty-source`. No user's camera-specific correction profile is bundled.
