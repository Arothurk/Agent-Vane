// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.3 hardware feedback abstraction: non-blocking haptic pulse
 * plus CO5300 panel brightness. Device implementation drives the board haptic
 * capability, the vibration motor (Board Manager ledc_ctrl), and the CO5300
 * panel brightness command; host builds compile to safe no-ops. */
#include "av_hw.h"

static bool s_available;
static bool s_active;
static uint8_t s_ticks_left;

#if defined(ESP_PLATFORM)
#include "esp_board_manager_includes.h"
#include "esp_err.h"
#include "esp_lcd_co5300.h"
#include "esp_log.h"
#include "driver/ledc.h"
#include "raylib_lite_example_board.h"

static const char *TAG = "av_hw";
static bool s_board_haptic;
static periph_ledc_handle_t *s_motor;

/* Board board_peripherals.yaml drives the vibration motor from a 10-bit LEDC
 * channel; the Board adapter's haptic hook uses ledc_set_duty_and_update(),
 * which needs the LEDC fade service and fails with ESP_FAIL on this build.
 * Fall back to the same Board Manager device with the non-fade set+update API. */
static bool motor_ledc_write(uint8_t strength)
{
    if (!s_motor) {
        return false;
    }
    const uint32_t duty = ((uint32_t)strength * 1023U) / 100U;
    if (ledc_set_duty(s_motor->speed_mode, s_motor->channel, duty) != ESP_OK) {
        return false;
    }
    return ledc_update_duty(s_motor->speed_mode, s_motor->channel) == ESP_OK;
}

static void hw_write(uint8_t strength)
{
    if (s_board_haptic &&
        raylib_lite_example_board_haptic_set(strength) == ESP_OK) {
        return;
    }
    s_board_haptic = false;
    if (!motor_ledc_write(strength)) {
        ESP_LOGW(TAG, "motor write failed strength=%u", (unsigned)strength);
    }
}

static bool brightness_apply(uint8_t percent)
{
    dev_display_lcd_handles_t *lcd = NULL;
    esp_err_t err = esp_board_manager_get_device_handle("display_lcd", (void **)&lcd);
    if (err != ESP_OK || !lcd || !lcd->panel_handle) {
        ESP_LOGW(TAG, "brightness=%u skipped: display unavailable (%s)",
                 (unsigned)percent, esp_err_to_name(err));
        return false;
    }
    err = esp_lcd_panel_co5300_set_brightness(lcd->panel_handle, percent);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "brightness=%u failed: %s", (unsigned)percent,
                 esp_err_to_name(err));
        return false;
    }
    ESP_LOGI(TAG, "brightness=%u applied", (unsigned)percent);
    return true;
}
#else
static bool s_board_haptic; static void *s_motor;
static void hw_write(uint8_t strength)
{
    (void)strength;
}
static bool brightness_apply(uint8_t percent)
{
    (void)percent;
    return false;
}
#endif

void av_hw_init(void)
{
    s_active = false;
    s_ticks_left = 0;
    s_board_haptic = false;
    s_motor = 0;
#if defined(ESP_PLATFORM)
    const esp_err_t err = raylib_lite_example_board_haptic_init();
    if (err == ESP_OK) {
        s_available = true;
        s_board_haptic = true;
        ESP_LOGI(TAG, "haptic=ready (board)");
    } else {
        ESP_LOGW(TAG, "board haptic init failed (%s); trying vibration_motor LEDC",
                 esp_err_to_name(err));
        s_available =
            esp_board_manager_get_device_handle("vibration_motor",
                                                (void **)&s_motor) == ESP_OK &&
            s_motor != NULL && motor_ledc_write(0);
        if (s_available) {
            ESP_LOGI(TAG, "haptic=ready (ledc ch=%d)", (int)s_motor->channel);
        } else {
            ESP_LOGE(TAG, "haptic=unavailable");
        }
    }
#else
    s_available = false;
#endif
    if (s_available) {
        hw_write(0);
    }
}

void av_hw_shutdown(void)
{
    av_hw_haptic_stop();
    s_available = false;
    s_board_haptic = false;
    s_motor = 0;
}

void av_hw_tick(uint32_t tick)
{
    (void)tick;
    if (!s_active) {
        return;
    }
    if (s_ticks_left > 0) {
        s_ticks_left--;
    }
    if (s_ticks_left == 0) {
        s_active = false;
        if (s_available) {
            hw_write(0);
        }
    }
}

void av_hw_haptic_pulse(uint8_t strength_pct, uint16_t duration_ms)
{
    if (!s_available || strength_pct == 0 || duration_ms == 0) {
#if defined(ESP_PLATFORM)
        if (!s_available && strength_pct != 0 && duration_ms != 0) {
            ESP_LOGW(TAG, "haptic=unavailable pulse skipped strength=%u ms=%u",
                     (unsigned)strength_pct, (unsigned)duration_ms);
        }
#endif
        av_hw_haptic_stop();
        return;
    }
    if (strength_pct > 100) {
        strength_pct = 100;
    }
    if (duration_ms > 600) {
        duration_ms = 600;
    }
    /* Round up to at least one 30 Hz tick. */
    uint32_t ticks = ((uint32_t)duration_ms * 30U + 999U) / 1000U;
    if (ticks > 255U) {
        ticks = 255U;
    }
    if (ticks == 0) {
        ticks = 1;
    }
    s_ticks_left = (uint8_t)ticks;
    s_active = true;
#if defined(ESP_PLATFORM)
    ESP_LOGI(TAG, "haptic pulse strength=%u ms=%u ticks=%u",
             (unsigned)strength_pct, (unsigned)duration_ms, (unsigned)ticks);
#endif
    hw_write(strength_pct);
}

void av_hw_haptic_stop(void)
{
    s_active = false;
    s_ticks_left = 0;
    if (s_available) {
        hw_write(0);
    }
}

bool av_hw_haptic_available(void)
{
    return s_available;
}

bool av_hw_brightness_set(uint8_t percent)
{
    if (percent > 100) {
        percent = 100;
    }
    return brightness_apply(percent);
}
