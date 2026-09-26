#!/usr/bin/env python3
"""
Verifies the WAV parsing + IMA ADPCM decode algorithm used by
src/services/audio_player.h against ffmpeg, which acts as a bit-exact oracle.

There is no host C++ compiler on this machine, so this script mirrors the C++ logic
one-to-one (same block layout, same round-robin nibble order, same predictor clamping,
same `fact`-chunk trimming) and asserts the decoded PCM is byte-identical to what
`ffmpeg -f s16le` produces for the same file. A match means the algorithm is correct;
the C++ is a direct transcription of the code below.

Usage:  python tools/verify_codec.py
"""

import os
import shutil
import struct
import subprocess
import sys

# --- tables copied verbatim from audio_player.h ---------------------------------------

INDEX_TABLE = [-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8]

STEP_TABLE = [
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60,
    66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371,
    408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707,
    1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132,
    7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
    27086, 29794, 32767,
]


def ima_decode(state, nibble):
    """Returns (sample, new_state); mirrors audio_ima_decode()."""
    predictor, step_index = state
    step = STEP_TABLE[step_index]

    diff = step >> 3
    if nibble & 1:
        diff += step >> 2
    if nibble & 2:
        diff += step >> 1
    if nibble & 4:
        diff += step
    if nibble & 8:
        diff = -diff

    predictor += diff
    predictor = max(-32768, min(32767, predictor))

    step_index += INDEX_TABLE[nibble]
    step_index = max(0, min(88, step_index))
    return predictor, (predictor, step_index)


# --- WAV parsing, mirroring audio_parse_wav() -----------------------------------------


def parse_wav(data):
    if len(data) < 12 or data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not RIFF/WAVE")

    info = {"format_tag": 0, "channels": 0, "sample_rate": 0, "bits": 0,
            "block_align": 0, "data_offset": 0, "data_size": 0,
            "total_samples": 0, "samples_per_block": 0}
    have_fmt = have_data = False

    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8

        if cid == b"fmt " and size >= 16:
            info["format_tag"], info["channels"], info["sample_rate"] = struct.unpack_from("<HHI", data, body)
            info["block_align"], info["bits"] = struct.unpack_from("<HH", data, body + 12)
            if info["format_tag"] == 0xFFFE:
                info["format_tag"] = 0x0001
            if info["format_tag"] == 0x0011 and size >= 20:
                info["samples_per_block"] = struct.unpack_from("<H", data, body + 18)[0]
            have_fmt = True
        elif cid == b"data":
            info["data_offset"] = body
            info["data_size"] = size
            have_data = True
        elif cid == b"fact" and size >= 4:
            info["total_samples"] = struct.unpack_from("<I", data, body)[0]

        pos = body + size + (size & 1)
        if have_fmt and have_data:
            break

    if not (have_fmt and have_data):
        raise ValueError("missing fmt or data chunk")

    if info["format_tag"] == 0x0011 and info["samples_per_block"] == 0:
        groups = (info["block_align"] - 4 * info["channels"]) // (4 * info["channels"])
        info["samples_per_block"] = groups * 8 + 1
    return info


# --- ADPCM block decode, mirroring audio_play_adpcm() ---------------------------------


def decode_adpcm(data, info, trim=True):
    ch = info["channels"]
    spi = info["samples_per_block"]
    block_align = info["block_align"]
    out = []          # interleaved int16, native channel count
    frames_done = 0
    off = info["data_offset"]
    end_of_data = min(len(data), off + info["data_size"])

    while off < end_of_data:
        block = data[off:off + block_align]
        off += block_align
        got = len(block)
        if got < 4 * ch:
            break

        state = [None] * ch
        buf = [0] * (spi * ch)
        for c in range(ch):
            hp = c * 4
            predictor = struct.unpack_from("<h", block, hp)[0]
            step_index = block[hp + 2]
            if step_index > 88:
                step_index = 88
            state[c] = (predictor, step_index)
            buf[c] = predictor

        p = 4 * ch
        sample_index = 1
        while p < got and sample_index < spi:
            for c in range(ch):
                if p >= got:
                    break
                for k in range(4):
                    if p >= got:
                        break
                    byte = block[p]
                    p += 1
                    s0, state[c] = ima_decode(state[c], byte & 0x0F)
                    s1, state[c] = ima_decode(state[c], (byte >> 4) & 0x0F)
                    idx = sample_index + k * 2
                    if idx < spi:
                        buf[idx * ch + c] = s0
                    if idx + 1 < spi:
                        buf[(idx + 1) * ch + c] = s1
            sample_index += 8

        decoded = min(sample_index, spi)
        frames = decoded
        if trim and info["total_samples"]:
            left = info["total_samples"] - frames_done
            if left <= 0:
                break
            frames = min(frames, left)
        frames_done += frames

        out.extend(buf[:frames * ch])

    return out


# --- helpers --------------------------------------------------------------------------


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr.decode(errors='replace')[:400]}")
    return r.stdout


def to_s16le(samples):
    """Interleaved int16 -> raw bytes at the native channel count."""
    return struct.pack("<%dh" % len(samples), *samples)


def check(name, wav_path, channels):
    data = open(wav_path, "rb").read()
    info = parse_wav(data)

    if info["format_tag"] == 0x0011:
        # Compare the *untrimmed* full-block decode: ffmpeg emits the encoder's padded
        # blocks, so trimming to the `fact` chunk first would compare different lengths.
        samples = decode_adpcm(data, info, trim=False)
        trimmed = len(decode_adpcm(data, info, trim=True)) // channels
    else:
        depth = info["bits"] // 8
        raw = data[info["data_offset"]:info["data_offset"] + info["data_size"]]
        samples = []
        for i in range(len(raw) // depth):
            if depth == 2:
                samples.append(struct.unpack_from("<h", raw, i * 2)[0])
            else:
                samples.append((raw[i] - 128) << 8)
        trimmed = len(samples) // channels

    mine = to_s16le(samples)
    ref = run(["ffmpeg", "-v", "error", "-i", wav_path,
               "-ac", str(channels), "-f", "s16le", "-acodec", "pcm_s16le", "-"])

    ok = mine == ref
    print(f"  {name:<34} tag=0x{info['format_tag']:04X} ch={info['channels']} "
          f"{info['sample_rate']}Hz {info['bits']}bit  mine={len(mine)}B ref={len(ref)}B  "
          f"{'MATCH' if ok else 'MISMATCH'}")

    if info["format_tag"] == 0x0011 and info["total_samples"]:
        print(f"      fact says {info['total_samples']} frames, trimmed decode = {trimmed} frames")

    if not ok:
        n = min(len(mine), len(ref)) // 2
        bad = [i for i in range(n) if mine[i * 2:i * 2 + 2] != ref[i * 2:i * 2 + 2]]
        if not bad:
            print(f"      content matches for all {n} overlapping samples; length differs")
        else:
            print(f"      first differing sample index: {bad[0]} of {n}")
            for i in bad[:5]:
                print(f"        sample {i}: mine={struct.unpack_from('<h', mine, i*2)[0]} "
                      f"ref={struct.unpack_from('<h', ref, i*2)[0]}")
    return ok


def main():
    if not run(["ffmpeg", "-version"]):
        pass  # presence already proven by the call above

    # Fixtures stay inside the project tree so the script works under sandboxed shells
    # that cannot write to the system temp directory.
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".verify_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    cases = []

    sources = {
        "sine440": 'sine=frequency=440:duration=0.35:sample_rate=22050',
        "sine1k": 'sine=frequency=1000:duration=0.2:sample_rate=16000',
        "pinknoise": 'anoisesrc=d=0.30:c=pink:r=22050:a=0.8',
        "sweep": 'sine=frequency=100:duration=0.3:sample_rate=22050',
    }

    print("Generating fixtures with ffmpeg...")
    for name, lavfi in sources.items():
        for ch in (1, 2):
            for codec, tag in (("adpcm_ima_wav", "adpcm"), ("pcm_s16le", "pcm16"), ("pcm_u8", "pcm8")):
                path = os.path.join(tmp, f"{name}_{ch}ch_{tag}.wav")
                run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", lavfi,
                     "-ac", str(ch), "-c:a", codec, path])
                cases.append((f"{name} {ch}ch {tag}", path, ch))

    print(f"Comparing {len(cases)} fixtures against ffmpeg decode:\n")
    failures = 0
    for name, path, ch in cases:
        try:
            if not check(name, path, ch):
                failures += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  {name:<34} ERROR: {exc}")
            failures += 1

    print()
    if failures:
        print(f"FAILED: {failures} of {len(cases)} fixtures did not match ffmpeg.")
        return 1
    print(f"OK: all {len(cases)} fixtures decode byte-identically to ffmpeg.")
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
