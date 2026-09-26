# Sound samples on Janjanbi

Short sound samples live in LittleFS on the ESP32-C3's internal 4 MB flash and are streamed
straight into the MAX98357A over I2S by `src/services/audio_player.h`. No SD card, no decoder
library, no Bluetooth audio.

## Codecs

The player reads canonical RIFF/WAVE files in two flavours:

| Codec | ffmpeg name | Cost on the C3 |
|---|---|---|
| 16-bit or 8-bit PCM | `pcm_s16le`, `pcm_u8` | Zero decode cost, lowest latency |
| IMA ADPCM (4 bit) | `adpcm_ima_wav` | A few instructions per sample, ~4x smaller |

MP3 is deliberately **not** supported. The ESP32-C3 is a single-core 160 MHz RV32IMC part
with no FPU and no PSRAM; a fixed-point MP3 decoder costs a GPL dependency, a large slice of
the app partition, and tens of percent of the CPU — all of which competes with the 144-LED
WS2812B strip. PCM and ADPCM need none of that and trigger with no latency.

## Quick start

```powershell
# 1. Convert your source audio into playback-ready samples in ..\data\effects\
.\tools\convert_samples.ps1 -Input ..\raw_audio -Mode adpcm

# 2. Upload the filesystem (this erases and rewrites LittleFS)
pio run -t uploadfs

# 3. Flash the firmware
pio run -t upload
```

Then play from your sketch:

```cpp
audio_play("/effects/chime.wav");
audio_set_volume(180);     // 0..255 fixed-point gain, 256 would be unity
audio_stop();
audio_is_playing();
audio_list_files();        // dumps the LittleFS contents to Serial
```

Mono is strongly recommended: the board drives one MAX98357A, and stereo only doubles flash
and DMA cost. The player duplicates mono samples into both I2S slots, so any `SD_MODE`
strapping on the amplifier reproduces them correctly.

## Capacity

The LittleFS partition is **1088 KB** (`0x110000`), defined by `partitions.csv` at the project
root. Rough capacity:

| Format | Bytes/s | Total |
|---|---|---|
| PCM 16-bit mono 22.05 kHz | 43 KB/s | ~25 s |
| IMA ADPCM mono 22.05 kHz | 11 KB/s | ~95 s |
| IMA ADPCM mono 16 kHz | 8 KB/s | ~135 s |

## Partition layout

`partitions.csv` widens both OTA app slots from the 1280 KB default to **1472 KB**, because
the audio service does not fit in the default table alongside WiFiManager and the Adafruit
libraries. LittleFS gives up the difference (1408 KB → 1088 KB).

> Changing the partition table moves partition offsets. Erase the flash once
> (`pio run -t erase`) before flashing this layout; an OTA update cannot migrate it.

## Verifying the codec

`tools/verify_codec.py` mirrors the decode algorithm from `audio_player.h` and checks it
against ffmpeg as a bit-exact oracle, across ADPCM and PCM, mono and stereo:

```powershell
python tools\verify_codec.py
```

## Files

- `convert_samples.ps1` — ffmpeg batch conversion into `data\effects\`
- `verify_codec.py` — proof that the WAV parser and ADPCM decoder match ffmpeg

Requires ffmpeg on `PATH` (`winget install Gyan.FFmpeg`).
