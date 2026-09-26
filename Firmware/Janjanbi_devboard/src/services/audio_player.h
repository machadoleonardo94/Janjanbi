//? ------------------------------------------------------------------------------------------
//*! Audio playback service for the MAX98357A I2S amplifier.
//*!
//*! Streams short sound samples stored on LittleFS straight into the I2S DMA. Supported
//*! containers are canonical RIFF/WAVE files, either uncompressed PCM (8 or 16 bit) or
//*! IMA ADPCM (format tag 0x0011, the format ffmpeg writes for `-c:a adpcm_ima_wav`).
//*!
//*! Why no MP3: the ESP32-C3 is a single-core 160 MHz RV32IMC part with no FPU and no PSRAM.
//*! A fixed-point MP3 decoder costs a GPL dependency, a large slice of the app partition and
//*! tens of percent of the CPU, all of which compete with the 144-LED WS2812B strip. PCM and
//*! ADPCM need no decoder library, no floating point and essentially no CPU, and give
//*! sample-accurate, low-latency triggering that is ideal for short effects.
//*!
//*! Architecture: one persistent FreeRTOS task owns the decode loop. i2s_channel_write()
//*! blocks once the DMA ring is full, which paces decoding to the sample rate exactly, so no
//*! software ring buffer or drift correction is required.
//? ------------------------------------------------------------------------------------------

#ifndef SERVICE_AUDIO_PLAYER
#define SERVICE_AUDIO_PLAYER

#include "shared/dependencies.h"
#include "driver/i2s_std.h"

//* ---------------------------------------------------------------------------------------
//* Tuning constants
//* ---------------------------------------------------------------------------------------

//* I2S DMA depth: 8 descriptors x 256 frames. At 22.05 kHz that is ~93 ms of slack, which
//* comfortably rides out the ~4.3 ms interrupt blackout of a 144-LED strip.show() and any
//* Wi-Fi stalls, while keeping the per-descriptor latency near 12 ms.
#define AUDIO_DMA_DESC_NUM 8
#define AUDIO_DMA_FRAME_NUM 256

//* Longest supported path in LittleFS.
#define AUDIO_PATH_MAX 96

//* PCM read chunk, in frames. Sized so the worst case (16-bit stereo) stays inside the
//* 4 KB source buffer and its stereo output inside the 4 KB destination buffer.
#define AUDIO_PCM_FRAMES_PER_READ 512

//* ---------------------------------------------------------------------------------------
//* Module state (single core, single writer: volatile is sufficient)
//* ---------------------------------------------------------------------------------------

static i2s_chan_handle_t audio_tx = NULL;       //!< I2S TX channel, created lazily
static uint32_t audio_i2s_rate = 0;             //!< Sample rate the channel currently runs at
static QueueHandle_t audio_queue = NULL;        //!< Depth-1 request queue (latest wins)
static bool audio_running = false;              //!< A sample is being decoded right now
static bool audio_stop_requested = false;       //!< Ask the decode loop to bail out
static uint8_t audio_volume = 180;              //!< 0..255 fixed-point gain, 256 would be unity

typedef struct audio_request
{
    char path[AUDIO_PATH_MAX];
} audio_request_t;

//* ---------------------------------------------------------------------------------------
//* WAV parsing
//* ---------------------------------------------------------------------------------------

typedef struct wav_info
{
    uint16_t format_tag;      //!< 0x0001 PCM, 0x0011 IMA ADPCM
    uint16_t channels;        //!< 1 or 2
    uint32_t sample_rate;
    uint16_t bits_per_sample;
    uint16_t block_align;
    uint32_t data_offset;     //!< Absolute file offset of the sample data
    uint32_t data_size;       //!< Bytes of sample data
    uint32_t total_samples;   //!< Per-channel frames, from the `fact` chunk when present (0 = unknown)
    uint16_t samples_per_block; //!< ADPCM only
} wav_info_t;

static uint16_t audio_rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t audio_rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

//* Walks the RIFF chunk list to locate `fmt `, `data` and `fact`.
//* Returns false and logs a reason if the file is not a usable WAV.
static bool audio_parse_wav(File &f, wav_info_t *info)
{
    uint8_t hdr[12];
    if (f.read(hdr, sizeof(hdr)) != sizeof(hdr))
    {
        Serial.println("[Audio] File too short to be a WAV");
        return false;
    }
    if (memcmp(hdr, "RIFF", 4) != 0 || memcmp(hdr + 8, "WAVE", 4) != 0)
    {
        Serial.println("[Audio] Not a RIFF/WAVE file");
        return false;
    }

    memset(info, 0, sizeof(*info));
    bool have_fmt = false;
    bool have_data = false;

    while (f.available() >= 8)
    {
        uint8_t chdr[8];
        if (f.read(chdr, sizeof(chdr)) != sizeof(chdr))
            break;

        uint32_t size = audio_rd32(chdr + 4);
        uint32_t body = f.position();

        if (memcmp(chdr, "fmt ", 4) == 0 && size >= 16)
        {
            uint8_t fmt[40];
            size_t want = size < sizeof(fmt) ? size : sizeof(fmt);
            if (f.read(fmt, want) != want)
                break;

            info->format_tag = audio_rd16(fmt + 0);
            info->channels = audio_rd16(fmt + 2);
            info->sample_rate = audio_rd32(fmt + 4);
            info->block_align = audio_rd16(fmt + 12);
            info->bits_per_sample = audio_rd16(fmt + 14);

            //* WAVE_FORMAT_EXTENSIBLE: trust the bit depth, the sub-format is PCM in practice.
            if (info->format_tag == 0xFFFE)
                info->format_tag = 0x0001;

            //* wSamplesPerBlock sits after cbSize in ADPCMWAVEFORMAT.
            if (info->format_tag == 0x0011 && size >= 20 && want >= 20)
                info->samples_per_block = audio_rd16(fmt + 18);

            have_fmt = true;
        }
        else if (memcmp(chdr, "data", 4) == 0)
        {
            info->data_offset = body;
            info->data_size = size;
            have_data = true;
        }
        else if (memcmp(chdr, "fact", 4) == 0 && size >= 4)
        {
            uint8_t fact[4];
            if (f.read(fact, sizeof(fact)) == sizeof(fact))
                info->total_samples = audio_rd32(fact);
        }

        //* Chunks are word aligned.
        if (!f.seek(body + size + (size & 1)))
            break;

        if (have_fmt && have_data)
            break;
    }

    if (!have_fmt || !have_data)
    {
        Serial.printf("[Audio] Malformed WAV (fmt=%d data=%d)\n", (int)have_fmt, (int)have_data);
        return false;
    }

    if (info->channels < 1 || info->channels > 2)
    {
        Serial.printf("[Audio] Unsupported channel count %u (only mono/stereo)\n", info->channels);
        return false;
    }

    if (info->format_tag == 0x0001)
    {
        if (info->bits_per_sample != 8 && info->bits_per_sample != 16)
        {
            Serial.printf("[Audio] Unsupported PCM depth %u (only 8/16 bit)\n", info->bits_per_sample);
            return false;
        }
        if (info->block_align == 0)
            info->block_align = info->channels * (info->bits_per_sample / 8);
    }
    else if (info->format_tag == 0x0011)
    {
        if (info->block_align <= 4 * info->channels)
        {
            Serial.println("[Audio] ADPCM block_align too small");
            return false;
        }
        if (info->samples_per_block == 0)
        {
            //* Derive it: each 4-byte group per channel holds 8 nibbles, plus the predictor.
            uint32_t groups = (info->block_align - 4 * info->channels) / (4 * info->channels);
            info->samples_per_block = (uint16_t)(groups * 8 + 1);
        }
    }
    else
    {
        Serial.printf("[Audio] Unsupported codec 0x%04X (need PCM or IMA ADPCM)\n", info->format_tag);
        return false;
    }

    return true;
}

//* ---------------------------------------------------------------------------------------
//* IMA ADPCM decoder (integer only - the C3 has no FPU)
//* ---------------------------------------------------------------------------------------

typedef struct ima_state
{
    int32_t predictor;
    int32_t step_index;
} ima_state_t;

static const int8_t audio_ima_index[16] = {-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8};

static const int16_t audio_ima_step[89] = {
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60,
    66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371,
    408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707,
    1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132,
    7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
    27086, 29794, 32767};

static inline int16_t audio_ima_decode(ima_state_t *st, uint8_t nibble)
{
    int32_t step = audio_ima_step[st->step_index];

    int32_t diff = step >> 3;
    if (nibble & 1)
        diff += step >> 2;
    if (nibble & 2)
        diff += step >> 1;
    if (nibble & 4)
        diff += step;
    if (nibble & 8)
        diff = -diff;

    st->predictor += diff;
    if (st->predictor > 32767)
        st->predictor = 32767;
    else if (st->predictor < -32768)
        st->predictor = -32768;

    st->step_index += audio_ima_index[nibble];
    if (st->step_index < 0)
        st->step_index = 0;
    else if (st->step_index > 88)
        st->step_index = 88;

    return (int16_t)st->predictor;
}

//* ---------------------------------------------------------------------------------------
//* I2S plumbing
//* ---------------------------------------------------------------------------------------

static void audio_i2s_teardown()
{
    if (audio_tx == NULL)
        return;
    i2s_channel_disable(audio_tx);
    i2s_del_channel(audio_tx);
    audio_tx = NULL;
    audio_i2s_rate = 0;
}

//* Creates the TX channel, or recreates it when the sample rate changes. Recreating rather
//* than reconfiguring keeps the code on APIs that are stable across IDF 5.x releases.
static bool audio_i2s_ensure(uint32_t sample_rate)
{
    if (audio_tx != NULL && audio_i2s_rate == sample_rate)
        return true;

    audio_i2s_teardown();

    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan_cfg.dma_desc_num = AUDIO_DMA_DESC_NUM;
    chan_cfg.dma_frame_num = AUDIO_DMA_FRAME_NUM;
    chan_cfg.auto_clear = true; //* Push silence instead of stale DMA data on underrun

    esp_err_t err = i2s_new_channel(&chan_cfg, &audio_tx, NULL);
    if (err != ESP_OK)
    {
        Serial.printf("[Audio] i2s_new_channel failed: %d\n", (int)err);
        audio_tx = NULL;
        return false;
    }

    i2s_std_config_t std_cfg = {};
    std_cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(sample_rate);
    //* Stereo slots even for mono sources: mono samples are duplicated into L and R so that
    //* any MAX98357A SD_MODE strapping (left channel or (L+R)/2) reproduces them correctly.
    std_cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO);
    std_cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    std_cfg.gpio_cfg.bclk = (gpio_num_t)I2S_BLCK;
    std_cfg.gpio_cfg.ws = (gpio_num_t)I2S_LRC;
    std_cfg.gpio_cfg.dout = (gpio_num_t)I2S_DOUT;
    std_cfg.gpio_cfg.din = I2S_GPIO_UNUSED;

    err = i2s_channel_init_std_mode(audio_tx, &std_cfg);
    if (err != ESP_OK)
    {
        Serial.printf("[Audio] i2s_channel_init_std_mode failed: %d\n", (int)err);
        audio_i2s_teardown();
        return false;
    }

    err = i2s_channel_enable(audio_tx);
    if (err != ESP_OK)
    {
        Serial.printf("[Audio] i2s_channel_enable failed: %d\n", (int)err);
        audio_i2s_teardown();
        return false;
    }

    audio_i2s_rate = sample_rate;
    Serial.printf("[Audio] I2S up: %u Hz, DOUT=%d BCLK=%d LRC=%d\n",
                  (unsigned)sample_rate, I2S_DOUT, I2S_BLCK, I2S_LRC);
    return true;
}

//* Applies the fixed-point volume and writes one interleaved stereo block. Blocks until the
//* DMA ring accepts the data, which is what paces the decoder.
static bool audio_write_block(const int16_t *stereo, size_t frames)
{
    if (frames == 0 || audio_tx == NULL)
        return true;

    static int16_t scaled[AUDIO_PCM_FRAMES_PER_READ * 2];
    size_t count = frames * 2;
    if (count > sizeof(scaled) / sizeof(scaled[0]))
        count = sizeof(scaled) / sizeof(scaled[0]);

    for (size_t i = 0; i < count; i++)
    {
        int32_t s = ((int32_t)stereo[i] * audio_volume) >> 8;
        if (s > 32767)
            s = 32767;
        else if (s < -32768)
            s = -32768;
        scaled[i] = (int16_t)s;
    }

    size_t written = 0;
    esp_err_t err = i2s_channel_write(audio_tx, scaled, count * sizeof(int16_t), &written, portMAX_DELAY);
    if (err != ESP_OK && err != ESP_ERR_TIMEOUT)
    {
        Serial.printf("[Audio] i2s write failed: %d\n", (int)err);
        return false;
    }
    return true;
}

//* ---------------------------------------------------------------------------------------
//* Playback
//* ---------------------------------------------------------------------------------------

static bool audio_play_pcm(File &f, const wav_info_t *info, uint8_t *src, int16_t *dst)
{
    const size_t bytes_per_frame = (size_t)info->channels * (info->bits_per_sample / 8);
    uint32_t remaining = info->data_size;

    while (remaining > 0 && !audio_stop_requested)
    {
        size_t frames = AUDIO_PCM_FRAMES_PER_READ;
        if ((uint64_t)frames * bytes_per_frame > remaining)
            frames = remaining / bytes_per_frame;
        if (frames == 0)
            break;

        size_t want = frames * bytes_per_frame;
        size_t got = f.read(src, want);
        if (got < bytes_per_frame)
            break;
        frames = got / bytes_per_frame;
        remaining -= (uint32_t)(frames * bytes_per_frame);

        if (info->bits_per_sample == 16)
        {
            const int16_t *in = (const int16_t *)src;
            for (size_t i = 0; i < frames; i++)
            {
                int16_t l = in[i * info->channels];
                int16_t r = (info->channels == 2) ? in[i * 2 + 1] : l;
                dst[i * 2] = l;
                dst[i * 2 + 1] = r;
            }
        }
        else //* 8-bit PCM in WAV is unsigned
        {
            for (size_t i = 0; i < frames; i++)
            {
                int16_t l = (int16_t)(((int32_t)src[i * info->channels] - 128) << 8);
                int16_t r = (info->channels == 2) ? (int16_t)(((int32_t)src[i * 2 + 1] - 128) << 8) : l;
                dst[i * 2] = l;
                dst[i * 2 + 1] = r;
            }
        }

        if (!audio_write_block(dst, frames))
            return false;
    }
    return true;
}

static bool audio_play_adpcm(File &f, const wav_info_t *info, uint8_t *src, int16_t *dst)
{
    const uint16_t channels = info->channels;
    const uint16_t spi = info->samples_per_block;
    ima_state_t st[2];
    uint32_t frames_done = 0;

    while (!audio_stop_requested)
    {
        size_t got = f.read(src, info->block_align);
        if (got < 4u * channels)
            break;

        //* Per-channel 4-byte header: int16 predictor, uint8 step index, uint8 reserved.
        for (uint16_t ch = 0; ch < channels; ch++)
        {
            const uint8_t *hp = src + ch * 4;
            st[ch].predictor = (int16_t)audio_rd16(hp);
            st[ch].step_index = hp[2];
            if (st[ch].step_index > 88)
                st[ch].step_index = 88;
            dst[ch] = (int16_t)st[ch].predictor;
        }

        //* Nibbles are interleaved in 4-byte (8 sample) groups, round robin per channel.
        //* One outer pass consumes 4 bytes per channel, so every channel advances 8 samples.
        const uint8_t *p = src + 4 * channels;
        const uint8_t *end = src + got;
        uint16_t sample_index = 1; //* index 0 holds the predictor

        while (p < end && sample_index < spi)
        {
            for (uint16_t ch = 0; ch < channels && p < end; ch++)
            {
                for (int k = 0; k < 4 && p < end; k++)
                {
                    uint8_t byte = *p++;
                    int16_t s0 = audio_ima_decode(&st[ch], byte & 0x0F);
                    int16_t s1 = audio_ima_decode(&st[ch], (byte >> 4) & 0x0F);

                    uint16_t idx = sample_index + (uint16_t)(k * 2);
                    if (idx < spi)
                        dst[(size_t)idx * channels + ch] = s0;
                    if (idx + 1 < spi)
                        dst[(size_t)(idx + 1) * channels + ch] = s1;
                }
            }
            sample_index += 8;
        }

        //* A short final block yields fewer samples than samples_per_block; never emit stale
        //* buffer contents for the samples that were not actually decoded.
        uint16_t decoded = sample_index < spi ? sample_index : spi;

        uint16_t frames = decoded;
        if (info->total_samples)
        {
            uint32_t left = info->total_samples - frames_done;
            if (left == 0)
                break;
            if (left < frames)
                frames = (uint16_t)left;
        }
        frames_done += frames;

        //* Expand mono to stereo in place, back to front.
        if (channels == 1)
            for (uint16_t i = frames; i > 0; i--)
            {
                dst[(i - 1) * 2] = dst[i - 1];
                dst[(i - 1) * 2 + 1] = dst[i - 1];
            }

        if (!audio_write_block(dst, frames))
            return false;
    }
    return true;
}

static bool audio_play_file(const char *path)
{
    File f = LittleFS.open(path, "r");
    if (!f)
    {
        Serial.printf("[Audio] Cannot open %s\n", path);
        return false;
    }

    wav_info_t info;
    if (!audio_parse_wav(f, &info))
    {
        f.close();
        return false;
    }

    if (!f.seek(info.data_offset))
    {
        Serial.println("[Audio] Seek to data failed");
        f.close();
        return false;
    }

    if (!audio_i2s_ensure(info.sample_rate))
    {
        f.close();
        return false;
    }

    Serial.printf("[Audio] %s: %s %u Hz %uch %u bit, %u bytes\n", path,
                  info.format_tag == 0x0011 ? "IMA-ADPCM" : "PCM",
                  (unsigned)info.sample_rate, info.channels, info.bits_per_sample,
                  (unsigned)info.data_size);

    //* Source and destination buffers sized per codec. 6 KB peak for PCM, ~16 KB for a
    //* large ADPCM block - both transient, freed before returning.
    size_t src_len, dst_len;
    if (info.format_tag == 0x0011)
    {
        src_len = info.block_align;
        dst_len = (size_t)info.samples_per_block * info.channels * sizeof(int16_t);
    }
    else
    {
        src_len = AUDIO_PCM_FRAMES_PER_READ * info.channels * (info.bits_per_sample / 8);
        dst_len = AUDIO_PCM_FRAMES_PER_READ * 2 * sizeof(int16_t);
    }

    uint8_t *src = (uint8_t *)malloc(src_len);
    int16_t *dst = (int16_t *)malloc(dst_len);
    if (src == NULL || dst == NULL)
    {
        Serial.printf("[Audio] Out of memory (need %u + %u bytes)\n", (unsigned)src_len, (unsigned)dst_len);
        free(src);
        free(dst);
        f.close();
        return false;
    }

    bool ok = (info.format_tag == 0x0011) ? audio_play_adpcm(f, &info, src, dst)
                                         : audio_play_pcm(f, &info, src, dst);

    free(src);
    free(dst);
    f.close();

    if (audio_stop_requested)
        Serial.println("[Audio] Stopped");
    return ok;
}

//* Persistent worker: sleeps on the request queue, so no task is created per sample.
static void audio_task(void *param)
{
    (void)param;
    audio_request_t req;
    for (;;)
    {
        if (xQueueReceive(audio_queue, &req, portMAX_DELAY) != pdTRUE)
            continue;

        //* Clear the abort flag before announcing "running" so a concurrent audio_play()
        //* can tell the difference between "abort this" and "queue the next one".
        audio_stop_requested = false;
        audio_running = true;
        audio_play_file(req.path);
        audio_running = false;
    }
}

//* ---------------------------------------------------------------------------------------
//* Public API
//* ---------------------------------------------------------------------------------------

//* Queues a WAV sample for playback. If something is already playing it is aborted first,
//* so the newest request always wins. Returns false only when the service is not running.
bool audio_play(const char *path)
{
    if (audio_queue == NULL || path == NULL || path[0] == '\0')
        return false;

    audio_request_t req = {};
    strncpy(req.path, path, AUDIO_PATH_MAX - 1);

    if (audio_running)
        audio_stop_requested = true;

    if (xQueueOverwrite(audio_queue, &req) != pdTRUE)
        return false;

    Serial.printf("[Audio] Queued %s\n", req.path);
    return true;
}

//* Requests the current sample stop. The DMA ring drains (~90 ms) before silence.
void audio_stop()
{
    audio_stop_requested = true;
}

bool audio_is_playing()
{
    return audio_running;
}

//* Fixed-point gain, 0..255 (256 would be unity). Default 180 to protect small speakers.
void audio_set_volume(uint8_t volume)
{
    audio_volume = volume;
}

uint8_t audio_get_volume()
{
    return audio_volume;
}

//* Lists the sample files present in LittleFS. Handy when checking an uploadfs result.
void audio_list_files()
{
    File root = LittleFS.open("/");
    if (!root || !root.isDirectory())
    {
        Serial.println("[Audio] LittleFS root unavailable");
        return;
    }
    Serial.println("[Audio] LittleFS contents:");
    File entry = root.openNextFile();
    while (entry)
    {
        Serial.printf("   %-32s %u bytes\n", entry.name(), (unsigned)entry.size());
        entry = root.openNextFile();
    }
}

void setup_AUDIO()
{
    Serial.println("[Audio] SETUP STARTED!");

    if (!LittleFS.begin(false))
    {
        Serial.println("[Audio] LittleFS mount failed (formatOnFail disabled)");
        Serial.println("[Audio] Upload samples with: pio run -t uploadfs");
    }
    else
    {
        audio_list_files();
    }

    if (audio_queue == NULL)
        audio_queue = xQueueCreate(1, sizeof(audio_request_t));

    //* The task blocks in i2s_channel_write() most of the time, so a modest priority above
    //* the Arduino loop task (1) is enough to keep the DMA ring fed.
    if (audio_queue != NULL)
        xTaskCreate(audio_task, "audio", 4096, NULL, 2, NULL);

    Serial.println("[Audio] SETUP FINISHED!");
}

#endif // SERVICE_AUDIO_PLAYER
