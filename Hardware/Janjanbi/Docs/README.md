# Janjanbi — design documents

Everything here describes the board as designed on **2026-11-21**, before the first fabrication run.
Read them in this order:

| File | What it is | Status |
|---|---|---|
| [`CAPABILITIES.md`](CAPABILITIES.md) | What the board can do — compute, storage, audio, power, the Bluetooth/Wi-Fi streaming question, synthesised sound, and every hard limit (§14) | current |
| [`Production review.md`](Production%20review.md) | The pre-fab review — schematic status and flaws (§4), layout status and flaws (§6), production files (§7), checklists (§9) | current |

The board files are `../Janjanbi.kicad_pcb` / `../Janjanbi.kicad_sch`; fabrication outputs are in
`../production/`. Firmware is `../../../Firmware/Janjanbi_devboard/`.

> **`../Notes/` is not about this board.** `esp32c3_pinmap.md`, `LSM6DS3TR-C_board_notes.md` and
> `LSM6DS3TR-C_library_evaluation.md` all analyse **`lux_minimus`**, the predecessor. They are useful
> as history and as a datasheet digest, but two things will mislead you:
>
> - the notes describe a Lux revision that carried an **LSM6DS3TR-C**; the Lux as built uses an
>   **MPU-6050**. Treat the IMU sections as Janjanbi's datasheet work, not as Lux's netlist;
> - Lux also has no audio path and a different pin budget, so its tables are not Janjanbi's.
>
> Janjanbi is the upgrade of that board: same user interface, the unused servo dropped, an LSM6DS3TR-C
> instead of the MPU-6050, and an audio path added. Lux's known antenna-placement problem is what the
> antenna keep-out in this revision exists to avoid — see `Production review.md` L9.
