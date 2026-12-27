# Low-Cost IIoT Constant True-Stress Polymer Creep Tester

Open-source firmware, optical Digital Image Correlation (DIC) extensometer, closed-loop PID force controller, custom KiCad PCB, curated experimental datasets, and figure reproduction scripts for a sub-$300 IIoT-enabled constant true-stress polymer creep testing apparatus designed with reference to ASTM D638, D2990, and E83.

This system was developed under a national PKM-KC research grant and is actively used in the Sampoerna University laboratory.

## Verified Performance Metrics

| Metric | Value | Notes |
| --- | --- | --- |
| Optical extensometer resolution | 4.18 µm | 4-dot OpenCV DIC tracking on 12 MP (4608 x 2592) frames with sub-pixel refinement |
| Empirical displacement accuracy | 1 µm | Verified via blind kinematic validation against leadscrew displacement |
| Average force deviation | 0.142% | Closed-loop ESP32 PID control within the ASTM +/-1% force tolerance corridor |
| Literature baseline agreement | $R^2 = 0.990$ | 6.87% variance compared against post-processed FDM PLA data (Dogan, 2022) |
| Estimated bill of materials | < $300 USD | Aluminum extrusion frame, NEMA 17 stepper, 100 kg load cell, ESP32, custom PCB |

## System Overview

| Mechanical Assembly (CAD) | Custom Controller PCB | Experimental Validation |
| :---: | :---: | :---: |
| ![3D CAD assembly of the constant true-stress polymer creep tester](figures/ExportHighResolutionImage.png) | ![Rendered 3D view of the custom ESP32/HX711/TMC2209 PCB](hardware/creeptester_electrical.png) | ![Experimental FDM PLA creep curve compared against Dogan (2022)](figures/Fig1_FDM_vs_Dogan.png) |

Additional system diagrams and schematic documentation:
- Hardware architecture and data flow: [`figures/PKM Flowchart Arsitektur Perangkat Keras dan Aliran Data.svg`](figures/PKM%20Flowchart%20Arsitektur%20Perangkat%20Keras%20dan%20Aliran%20Data.svg)
- Control logic flowchart: [`figures/PKM Flowchart Logika Kontrol Sistem.svg`](figures/PKM%20Flowchart%20Logika%20Kontrol%20Sistem.svg)
- Full electrical schematic PDF: [`hardware/schematic.pdf`](hardware/schematic.pdf)
- Fracture curve, true vs. engineering strain, and force validation plots: [`figures/`](figures/)

## Hardware Architecture and Pinout

Pin mappings below are verified directly against [`firmware/creeptester_v3_with_manual_handjog_safety/creeptester_v3_with_manual_handjog_safety.ino`](firmware/creeptester_v3_with_manual_handjog_safety/creeptester_v3_with_manual_handjog_safety.ino) and [`hardware/creeptester_electrical.kicad_sch`](hardware/creeptester_electrical.kicad_sch) ([`hardware/schematic.pdf`](hardware/schematic.pdf)).

| Subsystem | Reference | Signal / Net | ESP32D (`U2`) Pin | Notes |
| --- | --- | --- | --- | --- |
| HX711 Load Cell Amplifier (shielded) | `U3` | `DO/RX` (`DOUT`) | `GPIO 33` | 24-bit ADC serial data |
| HX711 Load Cell Amplifier (shielded) | `U3` | `CK/TX` (`SCK`) | `GPIO 32` | ADC clock |
| HX711 Load Cell Amplifier (shielded) | `U3` | `VCC` / `GND(AMP)` / `GND(LC)` | `3V3` / `GND` | Separate analog/amp ground returns tied at board `GND` |
| 4-Wire Load Cell (S-type) | `U4` | `VCC(RED)`, `A+(GREEN)`, `A-(WHITE)`, `GND(THIN/THICK)` | via `U3` | Connects directly to `U3` pins `out+`, `A+`, `A-`, and `GND` |
| TMC2209 Stepper Driver | `U5` | `DIR` | `GPIO 4` | Step direction |
| TMC2209 Stepper Driver | `U5` | `STEP` | `GPIO 16` | Step pulse output |
| TMC2209 Stepper Driver | `U5` | `EN` | `GPIO 21` | Active-LOW hardware enable |
| TMC2209 Stepper Driver | `U5` | `USART` (RX) | `GPIO 17` | Direct connection to `Serial2` RX |
| TMC2209 Stepper Driver | `U5` | `USART` (TX) | `GPIO 19` | Connected through 1 kOhm resistor `R1` to `USART` |
| TMC2209 Stepper Driver | `U5` | `VIO` / `VM` | `3V3` / `24V` | 24 V 5 A supply (`BT1`) decoupled by bulk electrolytic capacitor `C1` |
| Bipolar NEMA 17 Stepper | `M1` | `M1A`, `M1B`, `M2A`, `M2B` | via `U5` | Configured over UART: 1000 mA RMS, 16 microsteps, SpreadCycle enabled |

### Firmware Safety Watchdogs and Serial Protocol

The ESP32 communicates with the host Python script over USB serial at `115200` baud:

- **Host-to-ESP32 commands:** `T:<force_N>`, `PID:<Kp>,<Ki>,<Kd>`, `PING` (heartbeat), `J:U` (jog up), `J:D` (jog down), `STOP`, `SET_ZERO`
- **ESP32-to-Host telemetry:** `F:<filtered_force_N>` (exponentially smoothed with `alpha = 0.2`), plus command acknowledgements (`ACK_TARGET:`, `ACK_PID:`, `ACK_JOG:`, `ACK_STOP`, `ACK_ZERO:`)
- **Safety watchdogs:**
  - Overload ceiling: halts motion when `|filteredForce| > 1900.0 N`
  - Jog pre-tension stop: stops manual jogging when `|filteredForce| > 3.0 N`
  - Virtual endstops: halts outside `[-300000, +50000]` steps
  - Deadman's switch: halts closed-loop control if no `T:` or `PING` message is received within `5000 ms`
  - Integral anti-windup: integral error accumulates only when `|error| <= 15.0 N` and is clamped to `[-500.0, +500.0]`

## Repository Layout

```text
polymer-creep-dic-extensometer/
|-- analysis/
|   `-- plot_paper_figures.py
|-- data/
|   |-- 3H_EngineeringStress_Final.csv
|   |-- 3H_EngineeringStressforTrueStressComparison_Final.csv
|   |-- 3H_TrueStress.csv
|   |-- 64hourtest.csv
|   |-- DoganData.csv
|   `-- truestressfracture.csv
|-- figures/
|   |-- ExportHighResolutionImage.png
|   |-- Fig1_FDM_vs_Dogan.png
|   |-- Fig3_Fracture_Curve.png
|   |-- Fig4_Eng_vs_True.png
|   |-- Fig5_Force_Validation.png
|   |-- PKM Flowchart Arsitektur Perangkat Keras dan Aliran Data.svg
|   `-- PKM Flowchart Logika Kontrol Sistem.svg
|-- firmware/
|   |-- creeptester_v3_with_manual_handjog_safety/
|   |   `-- creeptester_v3_with_manual_handjog_safety.ino
|   `-- loadcell_calibration_and_testing/
|       `-- loadcell_calibration_and_testing.ino
|-- hardware/
|   |-- creeptester_electrical.kicad_pcb
|   |-- creeptester_electrical.kicad_prl
|   |-- creeptester_electrical.kicad_pro
|   |-- creeptester_electrical.kicad_sch
|   |-- creeptester_electrical.png
|   |-- gerbers.zip
|   `-- schematic.pdf
|-- vision/
|   |-- PID_Tuner.py
|   |-- calibration_checkerboard_9x6.png
|   |-- cameracalibration.py
|   |-- creep_tester_v4.py
|   |-- credentials.example.json
|   |-- kinematic_calibrator.py
|   |-- requirements.txt
|   `-- validation_dic.py
|-- .env.example
|-- .gitignore
|-- LICENSE
`-- README.md
```

## Setup and Usage

### 1. Flash the ESP32 Firmware

1. Open `firmware/creeptester_v3_with_manual_handjog_safety/creeptester_v3_with_manual_handjog_safety.ino` in the Arduino IDE (ESP32 board package).
2. Install the required libraries via Library Manager:
   - `HX711`
   - `AccelStepper`
   - `TMCStepper`
3. Verify the load cell calibration factor (`scale.set_scale(2239.58f)`) using the utility sketch in `firmware/loadcell_calibration_and_testing/loadcell_calibration_and_testing.ino` with a known reference mass. (The utility sketch pin constants have been aligned to `DOUT = GPIO 33` and `SCK = GPIO 32` to match the final PCB.)
4. Upload to the ESP32 and confirm `-> TMC2209 UART: SUCCESS` and `ESP32 Ready. Hardware Loop Armed.` over the serial monitor at `115200` baud.

### 2. Set Up the Python Environment

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r vision/requirements.txt
```

### 3. Camera Calibration and Metrology Validation

Run the following scripts from `vision/`:

1. **Lens distortion calibration:** Print `calibration_checkerboard_9x6.png` flat, run `python cameracalibration.py`, capture at least 15 frames (`s`), and compute `calibration_data.npz` (`c`).
2. **Kinematic scale calibration:** Run `python kinematic_calibrator.py` against a known `10.00 mm` leadscrew displacement to obtain the `mm/pixel` scale factor.
3. **Blind validation:** Update `SCALE_FACTOR_MM_PER_PIXEL` in `validation_dic.py` and run `python validation_dic.py` to verify optical displacement accuracy.
4. **Hardware PID tuning (optional standalone utility):** Run `python PID_Tuner.py` (or use Mode 4 inside `creep_tester_v4.py`).

### 4. Run Creep Tests (with Optional IIoT Cloud Sync)

Copy `.env.example` to `.env` if you want to customize the serial port or enable Google Sheets logging. To enable cloud sync:

1. Copy `vision/credentials.example.json` to `vision/credentials.json` and populate it with your own Google Cloud service account key (never commit real keys).
2. Share the target Google Sheet with the service account email.
3. Set `ESP_PORT`, `GOOGLE_SHEET_ID`, and `GOOGLE_CREDENTIALS_PATH` in your shell environment.

Then launch the main controller:

```bash
python vision/creep_tester_v4.py
```

Supported modes:
1. True Stress Mode (constant true stress using live transverse area estimation)
2. Engineering Stress Mode (constant force)
3. Custom Step-Loading Mode (multi-phase true or engineering stress profile)
4. Blind Hardware PID Tuner (camera-free raw force tracking with CSV logging)

When `GOOGLE_SHEET_ID` or `credentials.json` is not configured, cloud logging is automatically disabled and all telemetry is saved locally to CSV.

### 5. Reproduce Paper Figures

Six curated datasets from the publication are tracked under `data/`. To regenerate all eight vector PDF figures for the IMEC-APCOMS 2026 paper:

```bash
python analysis/plot_paper_figures.py
```

PDFs are written to `analysis/output/` by default (`Fig1_FDM_vs_Dogan.pdf` through `Fig8_Creep_Rate_Projection.pdf`). Pass `--output-dir <path>` to choose a different output location or `--show` to display plots interactively.

## Publication and Intellectual Property

- **Conference Paper:** Widjaja, A. P., Surya, C. K., Candera, M. I., & Saptaji, K. (2026). "A Cost-Effective, IIoT-Enabled Apparatus for Constant True Stress Creep Characterization of Polymers." *Proceedings of IMEC-APCOMS 2026*, Springer Lecture Notes in Mechanical Engineering (Peer-Reviewed, Accepted / In Press).
- **Registered Indonesian National Copyrights (DJKI):** `EC002026188944` and `EC002026188946` (Software and Technical Manual).
- **Portfolio Case Study:** https://aloysiuspaulwidjaja.github.io/#/creep-tester

## Collaborators

- Catherine Kusuma Surya (Sampoerna University)
- Marina Indira Candera (Sampoerna University)
- Advisor: Dr. Kushendarsyah Saptaji (Sampoerna University)

## License

This project is released under the MIT License. See [`LICENSE`](LICENSE) for details.
